"""PyQPanda topology-matching baseline helpers."""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, Tuple

import pyqpanda as pq

from .circuits import extract_cx_sequence

CX = Tuple[int, int]


@dataclass
class PyQPandaMetrics:
    swap: int
    gate_total: int
    depth: int


def _qpanda_config(physical_qubits: int, edges: Sequence[CX]) -> dict:
    adjacency: dict[str, list[dict[str, float]]] = {str(i): [] for i in range(physical_qubits)}
    seen: set[tuple[int, int]] = set()
    for src, dst in edges:
        if src == dst or (src, dst) in seen:
            continue
        adjacency[str(src)].append({"v": dst, "w": 1.0})
        seen.add((src, dst))

    return {
        "QGate": {
            "SingleGate": {"U3": {"time": 2}},
            "DoubleGate": {"CNOT": {"time": 5}, "CZ": {"time": 5}},
        },
        "QGateTimeSequence": {
            "QMeasureTimeSequence": 2,
            "QSwapTimeSequence": 2,
            "QGateControlTimeSequence": 2,
            "QGateSingleTimeSequence": 1,
            "QResetNodeTimeSequence": 1,
        },
        "QuantumChipArch": {
            "QubitCount": physical_qubits,
            "HighFrequencyQubit": [0] if physical_qubits > 0 else [],
            "CompensateAngle": {},
            "DoubleGateClock": 3,
            "SingleGateClock": 1,
            "adj": adjacency,
        },
    }


def topology_match_baseline(qc, physical_qubits: int, edges: Sequence[CX]) -> PyQPandaMetrics:
    qvm = pq.CPUQVM()
    qvm.set_configure(max(physical_qubits, 64), max(physical_qubits, 64))
    qvm.init_qvm()
    qubits = qvm.qAlloc_many(physical_qubits)
    prog = pq.QProg()
    for control, target in extract_cx_sequence(qc):
        prog << pq.CNOT(qubits[control], qubits[target])

    with tempfile.TemporaryDirectory() as tmp_dir:
        config_path = Path(tmp_dir) / "QPandaConfig.json"
        config_path.write_text(
            json.dumps(_qpanda_config(physical_qubits, edges), ensure_ascii=False),
            encoding="utf-8",
        )
        mapped_prog, _ = pq.topology_match(prog, qubits, qvm, str(config_path))

    info = pq.count_prog_info(mapped_prog)
    swap_num = pq.count_qgate_num(mapped_prog, int(pq.GateType.SWAP_GATE))
    qvm.finalize()
    return PyQPandaMetrics(
        swap=int(swap_num),
        gate_total=int(info.gate_num),
        depth=int(info.layer_num),
    )
