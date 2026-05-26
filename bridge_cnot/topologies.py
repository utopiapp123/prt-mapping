"""Small hardware coupling-map generators.

All default topologies are bidirectional, so a physical edge (u,v) allows both
CX(u,v) and CX(v,u). This keeps the prototype focused on bridge rewriting rather
than CNOT-direction synthesis with one-qubit gates.
"""

from __future__ import annotations

from collections import deque
from typing import Dict, Iterable, List, Optional, Set, Tuple

CX = Tuple[int, int]


def make_bidirectional(undirected_edges: Iterable[Tuple[int, int]]) -> List[CX]:
    edges: List[CX] = []
    for u, v in undirected_edges:
        edges.append((u, v))
        edges.append((v, u))
    return edges


def line_topology(n: int) -> List[CX]:
    return make_bidirectional((i, i + 1) for i in range(n - 1))


def ring_topology(n: int) -> List[CX]:
    base = [(i, i + 1) for i in range(n - 1)]
    if n > 2:
        base.append((n - 1, 0))
    return make_bidirectional(base)


def star_topology(n: int, center: int = 0) -> List[CX]:
    return make_bidirectional((center, i) for i in range(n) if i != center)


def grid_topology(rows: int, cols: int) -> List[CX]:
    undirected: List[Tuple[int, int]] = []
    for r in range(rows):
        for c in range(cols):
            idx = r * cols + c
            if c + 1 < cols:
                undirected.append((idx, idx + 1))
            if r + 1 < rows:
                undirected.append((idx, idx + cols))
    return make_bidirectional(undirected)


def default_topologies() -> Dict[str, Tuple[int, List[CX]]]:
    return {
        "line3": (3, line_topology(3)),
        "line4": (4, line_topology(4)),
        "line5": (5, line_topology(5)),
        "ring4": (4, ring_topology(4)),
        "star5": (5, star_topology(5, center=0)),
        "grid2x3": (6, grid_topology(2, 3)),
    }


def undirected_adjacency(n: int, edges: Iterable[CX]) -> List[Set[int]]:
    adj: List[Set[int]] = [set() for _ in range(n)]
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    return adj


def shortest_path(n: int, edges: Iterable[CX], src: int, dst: int) -> Optional[List[int]]:
    if src == dst:
        return [src]
    adj = undirected_adjacency(n, edges)
    parent = {src: None}
    q = deque([src])
    while q:
        u = q.popleft()
        for v in sorted(adj[u]):
            if v in parent:
                continue
            parent[v] = u
            if v == dst:
                path = [dst]
                cur = dst
                while parent[cur] is not None:
                    cur = parent[cur]
                    path.append(cur)
                path.reverse()
                return path
            q.append(v)
    return None


def edge_set(edges: Iterable[CX]) -> Set[CX]:
    return set(edges)
