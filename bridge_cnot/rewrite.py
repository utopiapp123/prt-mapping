"""Bridge-aware hardware-constrained CNOT rewriting.

This is the user's method, not a routing pass:
    logical CNOT circuit
    -> hardware rule/bridge replacement
    -> local GF(2) resynthesis
    -> final hardware-legal CNOT circuit

No SWAP is inserted and no mapping is updated.
"""

from __future__ import annotations

from functools import lru_cache
from itertools import combinations, permutations
from math import perm
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from .circuits import build_circuit, extract_cx_sequence
from .gf2 import CX, equivalent, matrix_of_sequence
from .layouts import Layout, format_layout, infer_physical_qubits, map_sequence_to_physical, normalize_layout
from .search import bfs_synthesize_legal_cnot
from .topologies import shortest_path

try:
    from qiskit import QuantumCircuit
except Exception:  # pragma: no cover
    QuantumCircuit = object  # type: ignore


def is_legal_sequence(seq: Iterable[CX], legal_edges: Set[CX]) -> bool:
    return all(g in legal_edges for g in seq)


def count_illegal(seq: Iterable[CX], legal_edges: Set[CX]) -> int:
    return sum(1 for g in seq if g not in legal_edges)


def bridge_distance2(control: int, middle: int, target: int) -> List[CX]:
    """Standard distance-2 bridge CNOT expansion.

    CX(control, target) == CX(control, middle) CX(middle, target)
                           CX(control, middle) CX(middle, target)
    """
    return [(control, middle), (middle, target), (control, middle), (middle, target)]


def synthesize_single_cx_on_path(
    control: int,
    target: int,
    n: int,
    edges: Sequence[CX],
    max_bridge_depth: int,
) -> List[CX]:
    """Synthesize one non-neighbor CX using only legal CNOTs on a shortest path.

    For distance 2, it uses the explicit bridge formula.
    For slightly longer paths, it falls back to exact BFS over the path subgraph.
    """
    legal_edges = set(edges)
    if (control, target) in legal_edges:
        return [(control, target)]

    path = shortest_path(n, edges, control, target)
    if path is None or len(path) < 2:
        raise ValueError(f"No hardware path between qubits {control} and {target}.")

    # Fast standard bridge for one middle qubit.
    if len(path) == 3:
        m = path[1]
        candidate = bridge_distance2(control, m, target)
        if is_legal_sequence(candidate, legal_edges):
            return candidate

    path_nodes = set(path)
    path_actions = [(c, t) for (c, t) in edges if c in path_nodes and t in path_nodes]
    target_matrix = matrix_of_sequence([(control, target)], n)
    candidate = bfs_synthesize_legal_cnot(
        target_matrix=target_matrix,
        n=n,
        legal_actions=path_actions,
        max_depth=max_bridge_depth,
    )
    if candidate is None:
        raise ValueError(
            f"Cannot synthesize CX({control},{target}) within max_bridge_depth={max_bridge_depth}. "
            f"Shortest path is {path}. Increase --max-bridge-depth or use smaller-distance benchmarks."
        )
    return candidate


def bridge_legalize_sequence(
    seq: Sequence[CX],
    n: int,
    edges: Sequence[CX],
    max_bridge_depth: int,
) -> List[CX]:
    legal_edges = set(edges)
    out: List[CX] = []
    for c, t in seq:
        if (c, t) in legal_edges:
            out.append((c, t))
        else:
            out.extend(synthesize_single_cx_on_path(c, t, n, edges, max_bridge_depth))
    return out


def local_resynthesize(
    seq: Sequence[CX],
    n: int,
    edges: Sequence[CX],
    max_window: int,
) -> List[CX]:
    """Repeatedly replace a local window by a shorter legal equivalent sequence."""
    legal_edges = set(edges)
    out = list(seq)
    changed = True

    while changed:
        changed = False
        i = 0
        while i < len(out):
            improved_here = False
            max_w = min(max_window, len(out) - i)
            for w in range(max_w, 1, -1):
                window = out[i : i + w]
                target_matrix = matrix_of_sequence(window, n)
                active = sorted({q for c, t in window for q in (c, t)})
                actions = [(c, t) for (c, t) in edges if c in active and t in active]

                candidate = bfs_synthesize_legal_cnot(
                    target_matrix=target_matrix,
                    n=n,
                    legal_actions=actions,
                    max_depth=w - 1,
                )
                if candidate is not None and len(candidate) < w:
                    assert is_legal_sequence(candidate, legal_edges)
                    assert equivalent(window, candidate, n)
                    out = out[:i] + candidate + out[i + w :]
                    changed = True
                    improved_here = True
                    break
            if not improved_here:
                i += 1
    return out


def interaction_distance_score(
    seq: Sequence[CX],
    layout: Sequence[int],
    physical_n: int,
    edges: Sequence[CX],
) -> int:
    score = 0
    for i, (control, target) in enumerate(seq):
        path = shortest_path(physical_n, edges, layout[control], layout[target])
        if path is None:
            return 10**9
        score += (len(path) - 1) * (len(seq) - i)
    return score


def candidate_layouts_for_logical_circuit(
    seq: Sequence[CX],
    logical_n: int,
    physical_n: int,
    edges: Sequence[CX],
    limit: int = 0,
) -> List[Layout]:
    effective_limit = limit
    if effective_limit <= 0:
        total_layouts = perm(physical_n, logical_n)
        effective_limit = total_layouts if total_layouts <= 120 else 120

    scored: List[Tuple[int, Layout]] = []
    for layout in permutations(range(physical_n), logical_n):
        scored.append((interaction_distance_score(seq, layout, physical_n, edges), layout))
    scored.sort(key=lambda item: (item[0], item[1]))

    chosen: List[Layout] = []
    seen: Set[Layout] = set()

    identity = tuple(range(logical_n))
    if physical_n >= logical_n and identity not in seen:
        chosen.append(identity)
        seen.add(identity)

    for _, layout in scored:
        if layout in seen:
            continue
        chosen.append(layout)
        seen.add(layout)
        if len(chosen) >= effective_limit:
            break
    return chosen


def logical_interaction_weights(seq: Sequence[CX]) -> dict[Tuple[int, int], int]:
    weights: dict[Tuple[int, int], int] = {}
    horizon = len(seq)
    for i, gate in enumerate(seq):
        weights[gate] = weights.get(gate, 0) + (horizon - i)
    return weights


def layout_proxy_score(
    seq: Sequence[CX],
    layout: Sequence[int],
    physical_n: int,
    edges: Sequence[CX],
) -> Tuple[int, int, str]:
    return (
        interaction_distance_score(seq, layout, physical_n, edges),
        sum(abs(layout[c] - layout[t]) for c, t in seq),
        format_layout(layout),
    )


def neighboring_layouts(
    layout: Layout,
    logical_seq: Sequence[CX],
    physical_n: int,
    edges: Sequence[CX],
    limit: int,
) -> List[Layout]:
    logical_n = len(layout)
    if logical_n <= 1:
        return []

    weights = logical_interaction_weights(logical_seq)
    scored_moves: List[Tuple[int, int, int]] = []
    for c, t in combinations(range(logical_n), 2):
        pair_weight = weights.get((c, t), 0) + weights.get((t, c), 0)
        scored_moves.append((-pair_weight, c, t))
    scored_moves.sort()

    neighbors: List[Layout] = []
    seen: Set[Layout] = set()
    used = set(layout)
    unused = [p for p in range(physical_n) if p not in used]

    for _, a, b in scored_moves:
        swapped = list(layout)
        swapped[a], swapped[b] = swapped[b], swapped[a]
        candidate = tuple(swapped)
        if candidate not in seen and candidate != layout:
            neighbors.append(candidate)
            seen.add(candidate)
        if len(neighbors) >= limit:
            break

    if len(neighbors) < limit:
        for logical_idx in range(logical_n):
            for physical in unused:
                moved = list(layout)
                moved[logical_idx] = physical
                candidate = tuple(moved)
                if candidate not in seen and len(set(candidate)) == logical_n:
                    neighbors.append(candidate)
                    seen.add(candidate)
                if len(neighbors) >= limit:
                    break
            if len(neighbors) >= limit:
                break

    neighbors.sort(key=lambda item: layout_proxy_score(logical_seq, item, physical_n, edges))
    return neighbors[:limit]


def localize_mapped_window(
    mapped_window: Sequence[CX],
    physical_n: int,
    edges: Sequence[CX],
) -> Tuple[List[CX], List[CX], List[int]]:
    nodes: Set[int] = set()
    for control, target in mapped_window:
        path = shortest_path(physical_n, edges, control, target)
        if path is None:
            raise ValueError(f"No hardware path between qubits {control} and {target}.")
        nodes.update(path)

    local_nodes = sorted(nodes)
    g2l = {node: i for i, node in enumerate(local_nodes)}
    local_window = [(g2l[c], g2l[t]) for c, t in mapped_window]
    local_edges = [(g2l[c], g2l[t]) for c, t in edges if c in g2l and t in g2l]
    return local_window, local_edges, local_nodes


def relabel_local_sequence(seq: Sequence[CX], local_nodes: Sequence[int]) -> List[CX]:
    return [(local_nodes[c], local_nodes[t]) for c, t in seq]


def optimize_mapped_window(
    mapped_window: Sequence[CX],
    physical_n: int,
    edges: Sequence[CX],
    max_window: int,
    max_bridge_depth: int,
) -> List[CX]:
    return list(
        _optimize_mapped_window_cached(
            mapped_window=tuple(mapped_window),
            physical_n=physical_n,
            edges=tuple(edges),
            max_window=max_window,
            max_bridge_depth=max_bridge_depth,
        )
    )


@lru_cache(maxsize=20000)
def _optimize_mapped_window_cached(
    mapped_window: Tuple[CX, ...],
    physical_n: int,
    edges: Tuple[CX, ...],
    max_window: int,
    max_bridge_depth: int,
) -> Tuple[CX, ...]:
    local_window, local_edges, local_nodes = localize_mapped_window(mapped_window, physical_n, edges)
    local_n = len(local_nodes)

    fallback = bridge_legalize_sequence(local_window, local_n, local_edges, max_bridge_depth)
    fallback = local_resynthesize(
        fallback,
        local_n,
        local_edges,
        max_window=max(2, min(max_window, len(fallback) if fallback else 2)),
    )
    best = fallback

    target_matrix = matrix_of_sequence(local_window, local_n)
    # Exact window-level synthesis is only practical on small local blocks.
    if local_n <= 4 and len(local_edges) <= 8 and len(best) > 0:
        candidate = bfs_synthesize_legal_cnot(
            target_matrix=target_matrix,
            n=local_n,
            legal_actions=local_edges,
            max_depth=len(best) - 1,
        )
        if candidate is not None and len(candidate) < len(best):
            best = candidate

    return tuple(relabel_local_sequence(best, local_nodes))


def sequence_cost(seq: Sequence[CX], n: int) -> Tuple[int, int]:
    qc = build_circuit(seq, n, name="cost")
    return len(seq), qc.depth() or 0


def gate_touches_active(gate: CX, active: Set[int]) -> bool:
    return gate[0] in active or gate[1] in active


def adaptive_logical_windows(
    logical_seq: Sequence[CX],
    max_window: int,
    max_active_qubits: int = 4,
) -> List[Tuple[int, int]]:
    windows: List[Tuple[int, int]] = []
    i = 0
    while i < len(logical_seq):
        active: Set[int] = set()
        end = i
        while end < len(logical_seq) and (end - i) < max_window:
            gate = logical_seq[end]
            next_active = active | {gate[0], gate[1]}
            if end > i and len(next_active) > max_active_qubits and not gate_touches_active(gate, active):
                break
            if end > i and len(next_active) > max_active_qubits:
                break
            active = next_active
            end += 1
        if end == i:
            end += 1
        windows.append((i, end))
        i = end
    return windows


def sliding_window_refine(
    seq: Sequence[CX],
    physical_n: int,
    edges: Sequence[CX],
    max_window: int,
    max_bridge_depth: int,
) -> List[CX]:
    out = list(seq)
    changed = True

    while changed:
        changed = False
        i = 0
        while i < len(out):
            improved_here = False
            max_w = min(max_window, len(out) - i)
            for w in range(max_w, 1, -1):
                window = out[i : i + w]
                candidate = optimize_mapped_window(
                    window,
                    physical_n,
                    edges,
                    max_window=max_window,
                    max_bridge_depth=max_bridge_depth,
                )
                if sequence_cost(candidate, physical_n) < sequence_cost(window, physical_n):
                    out = out[:i] + candidate + out[i + w :]
                    changed = True
                    improved_here = True
                    break
            if not improved_here:
                i += 1
    return out


def rewrite_sequence_with_static_layout(
    logical_seq: Sequence[CX],
    layout: Sequence[int],
    physical_n: int,
    edges: Sequence[CX],
    max_window: int,
    max_bridge_depth: int,
) -> List[CX]:
    out: List[CX] = []
    for start, end in adaptive_logical_windows(logical_seq, max_window=max_window):
        logical_window = logical_seq[start:end]
        mapped_window = map_sequence_to_physical(logical_window, layout)
        out.extend(
            optimize_mapped_window(
                mapped_window,
                physical_n,
                edges,
                max_window=max_window,
                max_bridge_depth=max_bridge_depth,
            )
        )
    out = sliding_window_refine(
        out,
        physical_n,
        edges,
        max_window=max_window,
        max_bridge_depth=max_bridge_depth,
    )
    return local_resynthesize(out, physical_n, edges, max_window=max_window)


def select_layout_and_rewrite(
    qc: QuantumCircuit,
    edges: Sequence[CX],
    max_window: int = 6,
    max_bridge_depth: int = 10,
    layout: Sequence[int] | None = None,
    num_physical_qubits: int | None = None,
    placement_candidates: int = 0,
    layout_refine_rounds: int = 3,
    layout_neighbor_limit: int = 12,
    layout_seed_limit: int = 6,
) -> Tuple[List[CX], Layout]:
    logical_n = qc.num_qubits
    physical_n = infer_physical_qubits(edges, fallback=logical_n)
    if num_physical_qubits is not None:
        physical_n = num_physical_qubits

    logical_seq = extract_cx_sequence(qc)
    if layout is not None:
        layouts = [normalize_layout(layout, logical_n, physical_qubits=physical_n)]
    else:
        layouts = candidate_layouts_for_logical_circuit(
            logical_seq,
            logical_n,
            physical_n,
            edges,
            limit=placement_candidates,
        )

    if layout is None and layout_seed_limit > 0:
        layouts = layouts[:layout_seed_limit]

    best_seq: Optional[List[CX]] = None
    best_layout: Optional[Layout] = None
    best_cost: Optional[Tuple[int, int, str]] = None
    rewrite_cache: dict[Layout, List[CX]] = {}

    def rewrite_for(candidate_layout: Layout) -> List[CX]:
        cached = rewrite_cache.get(candidate_layout)
        if cached is not None:
            return cached
        rewritten = rewrite_sequence_with_static_layout(
            logical_seq,
            candidate_layout,
            physical_n,
            edges,
            max_window=max_window,
            max_bridge_depth=max_bridge_depth,
        )
        rewrite_cache[candidate_layout] = rewritten
        return rewritten

    for seed_layout in layouts:
        current_layout = seed_layout
        visited: Set[Layout] = set()

        for _ in range(max(1, layout_refine_rounds)):
            if current_layout in visited:
                break
            visited.add(current_layout)
            try:
                rewritten = rewrite_for(current_layout)
                original_physical = map_sequence_to_physical(logical_seq, current_layout)
                if not equivalent(original_physical, rewritten, physical_n):
                    raise AssertionError("GF(2) equivalence check failed for logical block rewrite.")
                if not is_legal_sequence(rewritten, set(edges)):
                    raise AssertionError("Hardware-legality check failed for logical block rewrite.")

                rewritten_circuit = build_circuit(rewritten, physical_n, name=f"{qc.name}_candidate")
                candidate_cost = (len(rewritten), rewritten_circuit.depth() or 0, format_layout(current_layout))
                if best_cost is None or candidate_cost < best_cost:
                    best_seq = rewritten
                    best_layout = current_layout
                    best_cost = candidate_cost
            except ValueError:
                break

            if layout is not None:
                break

            improved_layout: Optional[Layout] = None
            improved_cost: Optional[Tuple[int, int, str]] = None
            for neighbor in neighboring_layouts(
                current_layout,
                logical_seq,
                physical_n,
                edges,
                limit=layout_neighbor_limit,
            ):
                if neighbor in visited:
                    continue
                try:
                    neighbor_rewrite = rewrite_for(neighbor)
                    neighbor_circuit = build_circuit(neighbor_rewrite, physical_n, name=f"{qc.name}_neighbor")
                    neighbor_cost = (len(neighbor_rewrite), neighbor_circuit.depth() or 0, format_layout(neighbor))
                    if improved_cost is None or neighbor_cost < improved_cost:
                        improved_layout = neighbor
                        improved_cost = neighbor_cost
                except ValueError:
                    continue

            if improved_layout is None or improved_cost is None or candidate_cost <= improved_cost:
                break
            current_layout = improved_layout

    if best_seq is None or best_layout is None:
        raise ValueError("No candidate static placement produced a legal swap-free rewrite.")
    return best_seq, best_layout


def logical_block_topology_rewrite(
    qc: QuantumCircuit,
    edges: Sequence[CX],
    max_window: int = 6,
    max_bridge_depth: int = 10,
    layout: Sequence[int] | None = None,
    num_physical_qubits: int | None = None,
    placement_candidates: int = 0,
    layout_refine_rounds: int = 3,
    layout_neighbor_limit: int = 12,
    layout_seed_limit: int = 6,
) -> Tuple[QuantumCircuit, Layout]:
    seq, chosen_layout = select_layout_and_rewrite(
        qc,
        edges=edges,
        max_window=max_window,
        max_bridge_depth=max_bridge_depth,
        layout=layout,
        num_physical_qubits=num_physical_qubits,
        placement_candidates=placement_candidates,
        layout_refine_rounds=layout_refine_rounds,
        layout_neighbor_limit=layout_neighbor_limit,
        layout_seed_limit=layout_seed_limit,
    )
    physical_n = infer_physical_qubits(edges, fallback=qc.num_qubits)
    if num_physical_qubits is not None:
        physical_n = num_physical_qubits
    return build_circuit(seq, physical_n, name=f"{qc.name}_logical_block_rewrite"), chosen_layout


def bridge_aware_hardware_rewrite(
    qc: QuantumCircuit,
    edges: Sequence[CX],
    max_window: int = 6,
    max_bridge_depth: int = 10,
    layout: Sequence[int] | None = None,
    num_physical_qubits: int | None = None,
    placement_candidates: int = 0,
    layout_refine_rounds: int = 3,
    layout_neighbor_limit: int = 12,
    layout_seed_limit: int = 6,
) -> QuantumCircuit:
    """Run the logical-window topology-aware rewrite.

    If no layout is given, the method searches over candidate static placements.
    Returns a final hardware-legal physical CNOT circuit. No SABRE and no SWAP.
    """
    rewritten, _ = logical_block_topology_rewrite(
        qc,
        edges=edges,
        max_window=max_window,
        max_bridge_depth=max_bridge_depth,
        layout=layout,
        num_physical_qubits=num_physical_qubits,
        placement_candidates=placement_candidates,
        layout_refine_rounds=layout_refine_rounds,
        layout_neighbor_limit=layout_neighbor_limit,
        layout_seed_limit=layout_seed_limit,
    )
    return rewritten
