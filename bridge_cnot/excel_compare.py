"""Run Excel-oriented baseline comparisons and fill the workbook."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import openpyxl
import pandas as pd
from qiskit import transpile
from qiskit.transpiler import CouplingMap

from .circuits import count_ops
from .excel_benchmarks import make_excel_benchmarks
from .pyqpanda_baseline import topology_match_baseline
from .rewrite import logical_block_topology_rewrite
from .topologies import grid_topology, line_topology, ring_topology

CX = Tuple[int, int]

SHEET_TO_TOPOLOGY = {
    "填写表": "line",
    "线性拓扑": "line",
    "环形拓扑": "ring",
    "网格拓扑": "grid",
}

SMALL_SCALE_LAST_ROW = 21
MEDIUM_SCALE_FIRST_ROW = 22
MEDIUM_SCALE_LAST_ROW = 41


@dataclass
class TopologySpec:
    kind: str
    logical_qubits: int
    physical_qubits: int
    edges: List[CX]
    label: str


@dataclass
class MethodMetrics:
    swap: int
    gate_total: int
    depth: int
    note: str = ""


def _grid_dimensions_for_logical_qubits(logical_qubits: int) -> tuple[int, int]:
    if logical_qubits <= 2:
        return 1, logical_qubits

    best: tuple[int, int] | None = None
    for rows in range(2, logical_qubits + 1):
        cols = (logical_qubits + rows - 1) // rows
        if rows > cols:
            continue
        candidate = (rows, cols)
        if best is None:
            best = candidate
            continue
        cand_key = (rows * cols, abs(rows - cols), cols)
        best_key = (best[0] * best[1], abs(best[0] - best[1]), best[1])
        if cand_key < best_key:
            best = candidate
    assert best is not None
    return best


def topology_spec(kind: str, logical_qubits: int) -> TopologySpec:
    if kind == "line":
        return TopologySpec(kind, logical_qubits, logical_qubits, line_topology(logical_qubits), f"line{logical_qubits}")
    if kind == "ring":
        return TopologySpec(kind, logical_qubits, logical_qubits, ring_topology(logical_qubits), f"ring{logical_qubits}")
    if kind == "grid":
        rows, cols = _grid_dimensions_for_logical_qubits(logical_qubits)
        physical_qubits = rows * cols
        return TopologySpec(kind, logical_qubits, physical_qubits, grid_topology(rows, cols), f"grid{rows}x{cols}")
    raise ValueError(f"Unsupported topology kind: {kind}")


def _qiskit_baseline_metrics(qc, edges: List[CX], seed: int) -> MethodMetrics:
    routed = transpile(
        qc,
        coupling_map=CouplingMap(list(edges)),
        layout_method="sabre",
        routing_method="sabre",
        seed_transpiler=seed,
        optimization_level=0,
        basis_gates=["cx", "swap"],
    )
    count_map = routed.count_ops()
    return MethodMetrics(
        swap=int(count_map.get("swap", 0)),
        gate_total=int(sum(count_map.values())),
        depth=int(routed.depth() or 0),
    )


def _ours_metrics(qc, spec: TopologySpec) -> MethodMetrics:
    rewritten, chosen_layout = logical_block_topology_rewrite(
        qc,
        edges=spec.edges,
        layout=tuple(range(qc.num_qubits)),
        num_physical_qubits=spec.physical_qubits,
        max_bridge_depth=max(16, spec.physical_qubits * 4),
    )
    return MethodMetrics(
        swap=0,
        gate_total=int(count_ops(rewritten, "cx")),
        depth=int(rewritten.depth() or 0),
        note=f"selected_layout={','.join(str(x) for x in chosen_layout)}",
    )


def _write_method_cells(ws, row: int, start_col: int, metrics: MethodMetrics) -> None:
    ws.cell(row=row, column=start_col, value=metrics.swap)
    ws.cell(row=row, column=start_col + 1, value=metrics.gate_total)
    ws.cell(row=row, column=start_col + 2, value=metrics.depth)


def _combined_note(spec: TopologySpec, pyqpanda_note: str, qiskit_note: str, ours_note: str) -> str:
    note_parts = [f"CNOT skeleton; device={spec.label}; physical_qubits={spec.physical_qubits}"]
    for extra in (pyqpanda_note, qiskit_note, ours_note):
        if extra:
            note_parts.append(extra)
    return "; ".join(note_parts)


def fill_excel_rows(
    workbook_path: str | Path,
    row_start: int,
    row_end: int,
    out_dir: str | Path = "results_excel_small",
    seed: int = 7,
) -> pd.DataFrame:
    workbook_path = Path(workbook_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    benchmarks = make_excel_benchmarks()
    wb = openpyxl.load_workbook(workbook_path)
    backup_path = workbook_path.with_name(f"{workbook_path.stem}.backup{workbook_path.suffix}")
    shutil.copy2(workbook_path, backup_path)

    rows: List[Dict[str, object]] = []

    for sheet_name, topo_kind in SHEET_TO_TOPOLOGY.items():
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        for row_idx in range(row_start, row_end + 1):
            benchmark_name = ws.cell(row=row_idx, column=2).value
            logical_qubits = int(ws.cell(row=row_idx, column=3).value)
            if benchmark_name not in benchmarks:
                raise KeyError(f"Benchmark '{benchmark_name}' is not defined in the Excel benchmark set.")

            qc = benchmarks[benchmark_name]
            spec = topology_spec(topo_kind, logical_qubits)
            print(f"[{sheet_name}][row {row_idx}] {benchmark_name} on {spec.label}")

            pyqpanda_metrics = topology_match_baseline(qc, spec.physical_qubits, spec.edges)
            qiskit_metrics = _qiskit_baseline_metrics(qc, spec.edges, seed=seed)
            ours_failure = ""
            try:
                ours_metrics = _ours_metrics(qc, spec)
            except Exception as exc:
                ours_metrics = MethodMetrics(swap=0, gate_total=0, depth=0, note="")
                ours_failure = f"ours_failed={exc}"

            _write_method_cells(ws, row_idx, 5, MethodMetrics(pyqpanda_metrics.swap, pyqpanda_metrics.gate_total, pyqpanda_metrics.depth))
            _write_method_cells(ws, row_idx, 8, qiskit_metrics)
            _write_method_cells(ws, row_idx, 11, ours_metrics)
            note_text = _combined_note(spec, "", "", ours_metrics.note)
            if ours_failure:
                note_text = f"{note_text}; {ours_failure}"
            ws.cell(row=row_idx, column=15, value=note_text)

            rows.append({
                "sheet": sheet_name,
                "row": row_idx,
                "topology": topo_kind,
                "benchmark": benchmark_name,
                "logical_qubits": logical_qubits,
                "physical_qubits": spec.physical_qubits,
                "pyqpanda_swap": pyqpanda_metrics.swap,
                "pyqpanda_gate_total": pyqpanda_metrics.gate_total,
                "pyqpanda_depth": pyqpanda_metrics.depth,
                "qiskit_swap": qiskit_metrics.swap,
                "qiskit_gate_total": qiskit_metrics.gate_total,
                "qiskit_depth": qiskit_metrics.depth,
                "ours_swap": ours_metrics.swap,
                "ours_gate_total": ours_metrics.gate_total,
                "ours_depth": ours_metrics.depth,
                "note": note_text,
            })
            wb.save(workbook_path)

    wb.save(workbook_path)
    df = pd.DataFrame(rows)
    csv_name = f"excel_rows_{row_start}_{row_end}.csv"
    df.to_csv(out_dir / csv_name, index=False, encoding="utf-8-sig")
    return df


def fill_excel_small_scale(
    workbook_path: str | Path,
    out_dir: str | Path = "results_excel_small",
    seed: int = 7,
) -> pd.DataFrame:
    return fill_excel_rows(
        workbook_path=workbook_path,
        row_start=2,
        row_end=SMALL_SCALE_LAST_ROW,
        out_dir=out_dir,
        seed=seed,
    )


def fill_excel_medium_scale(
    workbook_path: str | Path,
    out_dir: str | Path = "results_excel_medium",
    seed: int = 7,
) -> pd.DataFrame:
    return fill_excel_rows(
        workbook_path=workbook_path,
        row_start=MEDIUM_SCALE_FIRST_ROW,
        row_end=MEDIUM_SCALE_LAST_ROW,
        out_dir=out_dir,
        seed=seed,
    )
