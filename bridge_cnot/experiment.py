"""Experiment runner: our bridge rewrite vs SABRE on multiple topologies."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

from .circuits import count_ops, depth, extract_cx_sequence, make_benchmarks
from .gf2 import equivalent
from .layouts import format_layout, map_sequence_to_physical, normalize_layout
from .rewrite import count_illegal, logical_block_topology_rewrite
from .sabre import sabre_baseline
from .topologies import default_topologies

CX = Tuple[int, int]


@dataclass
class RunConfig:
    max_window: int = 6
    max_bridge_depth: int = 10
    seed: int = 7
    include_auto_sabre: bool = True
    fixed_layout: Optional[Tuple[int, ...]] = None
    placement_candidates: int = 0
    layout_refine_rounds: int = 3
    layout_neighbor_limit: int = 12
    layout_seed_limit: int = 6


def cx_equiv_count(qc) -> int:
    # If SWAP remains, count it as three CX. Usually the chosen basis decomposes SWAP.
    return count_ops(qc, "cx") + 3 * count_ops(qc, "swap")


def is_benchmark_compatible(
    qc,
    topology_n: int,
    layout: Optional[Sequence[int]] = None,
) -> bool:
    if layout is None:
        # Keep the default experiment identical to the original prototype:
        # identity layout and no extra physical qubits.
        return qc.num_qubits == topology_n
    try:
        normalize_layout(layout, qc.num_qubits, physical_qubits=topology_n)
    except ValueError:
        return False
    return True


def row_for_method(
    topology: str,
    benchmark: str,
    method: str,
    qc,
    edges: Sequence[CX],
    status: str,
    note: str = "",
    layout: Optional[Sequence[int]] = None,
    layout_label: Optional[str] = None,
    comparison_case: str = "default",
) -> Dict[str, object]:
    seq = None
    illegal = None
    try:
        seq = extract_cx_sequence(qc)
        illegal = count_illegal(seq, set(edges))
    except Exception:
        illegal = None

    return {
        "topology": topology,
        "benchmark": benchmark,
        "method": method,
        "status": status,
        "layout": layout_label if layout_label is not None else format_layout(layout),
        "comparison_case": comparison_case,
        "n_qubits": qc.num_qubits,
        "cx": count_ops(qc, "cx"),
        "swap": count_ops(qc, "swap"),
        "cx_equiv": cx_equiv_count(qc),
        "depth": depth(qc),
        "illegal_cx": illegal,
        "note": note,
    }


def run_all(config: RunConfig) -> pd.DataFrame:
    benches = make_benchmarks()
    tops = default_topologies()
    rows: List[Dict[str, object]] = []

    for topo_name, (topo_n, edges) in tops.items():
        for bench_name, qc in benches.items():
            if not is_benchmark_compatible(qc, topo_n, config.fixed_layout):
                continue

            original_seq = extract_cx_sequence(qc)
            comparison_case = (
                f"fixed:{format_layout(config.fixed_layout)}"
                if config.fixed_layout is not None
                else "layout_search"
            )
            baseline_layout = normalize_layout(config.fixed_layout, qc.num_qubits, physical_qubits=topo_n)
            original_layout_note = (
                f"logical_only; comparison_case={comparison_case}; baseline_layout={format_layout(baseline_layout)}"
            )
            rows.append(
                row_for_method(
                    topo_name,
                    bench_name,
                    "original",
                    qc,
                    edges,
                    "ok",
                    note=original_layout_note,
                    layout=baseline_layout,
                    comparison_case=comparison_case,
                )
            )

            # SABRE baseline with a fixed user-specified layout.
            try:
                sabre_fixed = sabre_baseline(
                    qc,
                    edges,
                    seed=config.seed,
                    mode="fixed",
                    initial_layout=baseline_layout,
                )
                rows.append(
                    row_for_method(
                        topo_name,
                        bench_name,
                        "sabre_fixed",
                        sabre_fixed,
                        edges,
                        "ok",
                        layout=baseline_layout,
                        comparison_case=comparison_case,
                    )
                )
            except Exception as exc:
                rows.append({
                    "topology": topo_name, "benchmark": bench_name, "method": "sabre_fixed",
                    "status": "failed", "layout": format_layout(baseline_layout),
                    "comparison_case": comparison_case,
                    "n_qubits": qc.num_qubits, "cx": None, "swap": None,
                    "cx_equiv": None, "depth": None, "illegal_cx": None, "note": str(exc),
                })

            # Optional SABRE with SABRE layout + routing.
            if config.include_auto_sabre:
                try:
                    sabre_auto = sabre_baseline(qc, edges, seed=config.seed, mode="auto")
                    rows.append(
                        row_for_method(
                            topo_name,
                            bench_name,
                            "sabre_auto",
                            sabre_auto,
                            edges,
                            "ok",
                            layout_label="auto",
                            note="auto_layout",
                            comparison_case=comparison_case,
                        )
                    )
                except Exception as exc:
                    rows.append({
                        "topology": topo_name, "benchmark": bench_name, "method": "sabre_auto",
                        "status": "failed", "layout": "auto",
                        "comparison_case": comparison_case,
                        "n_qubits": qc.num_qubits, "cx": None, "swap": None,
                        "cx_equiv": None, "depth": None, "illegal_cx": None, "note": str(exc),
                    })

            # Ours: local logical-block rewrite under topology constraints, no SWAP.
            try:
                ours, chosen_layout = logical_block_topology_rewrite(
                    qc,
                    edges=edges,
                    max_window=config.max_window,
                    max_bridge_depth=config.max_bridge_depth,
                    layout=config.fixed_layout,
                    num_physical_qubits=topo_n,
                    placement_candidates=config.placement_candidates,
                    layout_refine_rounds=config.layout_refine_rounds,
                    layout_neighbor_limit=config.layout_neighbor_limit,
                    layout_seed_limit=config.layout_seed_limit,
                )
                ours_seq = extract_cx_sequence(ours)
                original_physical = map_sequence_to_physical(original_seq, chosen_layout)
                ok_equiv = equivalent(original_physical, ours_seq, topo_n)
                rows.append(row_for_method(
                    topo_name,
                    bench_name,
                    "ours_logical_block_rewrite",
                    ours,
                    edges,
                    "ok" if ok_equiv else "failed",
                    note=(
                        f"GF2_equiv=True; no_swap=True; selected_layout={format_layout(chosen_layout)}"
                        if ok_equiv
                        else f"GF2_equiv=False; selected_layout={format_layout(chosen_layout)}"
                    ),
                    layout=chosen_layout,
                    comparison_case=comparison_case,
                ))
            except Exception as exc:
                rows.append({
                    "topology": topo_name, "benchmark": bench_name, "method": "ours_logical_block_rewrite",
                    "status": "failed", "layout": "search_failed" if config.fixed_layout is None else format_layout(baseline_layout),
                    "comparison_case": comparison_case,
                    "n_qubits": qc.num_qubits, "cx": None, "swap": None,
                    "cx_equiv": None, "depth": None, "illegal_cx": None, "note": str(exc),
                })

    return pd.DataFrame(rows)


def summarize_vs_baseline(df: pd.DataFrame) -> pd.DataFrame:
    """Create a compact table comparing ours against SABRE fixed-layout."""
    ok = df[df["status"] == "ok"].copy()
    pivot = ok.pivot_table(
        index=["topology", "benchmark", "comparison_case"],
        columns="method",
        values=["cx_equiv", "depth", "illegal_cx"],
        aggfunc="first",
    )
    # Flatten MultiIndex columns.
    pivot.columns = [f"{a}_{b}" for a, b in pivot.columns]
    pivot = pivot.reset_index()

    if "cx_equiv_ours_logical_block_rewrite" in pivot and "cx_equiv_sabre_fixed" in pivot:
        pivot["ours_minus_sabre_fixed_cx_equiv"] = pivot["cx_equiv_ours_logical_block_rewrite"] - pivot["cx_equiv_sabre_fixed"]
    if "depth_ours_logical_block_rewrite" in pivot and "depth_sabre_fixed" in pivot:
        pivot["ours_minus_sabre_fixed_depth"] = pivot["depth_ours_logical_block_rewrite"] - pivot["depth_sabre_fixed"]
    return pivot


def save_outputs(df: pd.DataFrame, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "raw_results.csv", index=False, encoding="utf-8-sig")
    summary = summarize_vs_baseline(df)
    summary.to_csv(out_dir / "summary_vs_sabre_fixed.csv", index=False, encoding="utf-8-sig")
