"""Qiskit circuit helpers and small CNOT-only benchmarks."""

from __future__ import annotations

import random
from typing import Dict, Iterable, List, Optional, Tuple

from qiskit import QuantumCircuit

CX = Tuple[int, int]


def extract_cx_sequence(qc: QuantumCircuit) -> List[CX]:
    seq: List[CX] = []
    for inst in qc.data:
        op = inst.operation
        if op.name != "cx":
            raise ValueError(f"This prototype only supports CNOT-only circuits; found gate: {op.name}")
        c = qc.find_bit(inst.qubits[0]).index
        t = qc.find_bit(inst.qubits[1]).index
        seq.append((c, t))
    return seq


def try_extract_cx_sequence(qc: QuantumCircuit) -> Optional[List[CX]]:
    try:
        return extract_cx_sequence(qc)
    except ValueError:
        return None


def build_circuit(seq: Iterable[CX], n: int, name: str = "circuit") -> QuantumCircuit:
    qc = QuantumCircuit(n, name=name)
    for c, t in seq:
        qc.cx(c, t)
    return qc


def count_ops(qc: QuantumCircuit, opname: str) -> int:
    return int(qc.count_ops().get(opname, 0))


def depth(qc: QuantumCircuit) -> int:
    d = qc.depth()
    return 0 if d is None else int(d)


def make_benchmarks() -> Dict[str, QuantumCircuit]:
    """Small CNOT-only logical benchmarks.

    The set intentionally contains non-neighbor CNOTs under sparse topologies.
    Some cases have cancellations after bridge expansion, which gives the local
    resynthesis stage something to simplify.
    """
    b: Dict[str, QuantumCircuit] = {}

    qc = QuantumCircuit(3, name="b3_remote_02")
    qc.cx(0, 2)
    b[qc.name] = qc

    qc = QuantumCircuit(3, name="b3_remote_neighbor")
    qc.cx(0, 2)
    qc.cx(0, 1)
    b[qc.name] = qc

    qc = QuantumCircuit(3, name="b3_double_remote_cancel")
    qc.cx(0, 2)
    qc.cx(0, 2)
    b[qc.name] = qc

    qc = QuantumCircuit(4, name="b4_mixed_distance2")
    qc.cx(0, 2)
    qc.cx(1, 3)
    qc.cx(0, 1)
    qc.cx(2, 3)
    b[qc.name] = qc

    qc = QuantumCircuit(4, name="b4_chain_interactions")
    qc.cx(0, 2)
    qc.cx(2, 3)
    qc.cx(1, 3)
    qc.cx(0, 1)
    b[qc.name] = qc

    qc = QuantumCircuit(5, name="b5_several_distance2")
    qc.cx(0, 2)
    qc.cx(2, 4)
    qc.cx(1, 3)
    qc.cx(0, 1)
    qc.cx(3, 4)
    b[qc.name] = qc

    qc = QuantumCircuit(6, name="b6_grid_like")
    qc.cx(0, 2)
    qc.cx(1, 4)
    qc.cx(3, 5)
    qc.cx(0, 3)
    qc.cx(2, 5)
    b[qc.name] = qc

    # QFT-style all-to-all interaction skeletons, keeping only the two-qubit
    # dependency pattern and instantiating it with CX gates.
    for n in (3, 4, 5, 6):
        qc = QuantumCircuit(n, name=f"qft{n}_skeleton")
        for control in range(n):
            for target in range(control + 1, n):
                qc.cx(control, target)
        b[qc.name] = qc

    # Deterministic random linear reversible circuits.
    random_specs = [
        (3, 6, 11, "random_lr3_a"),
        (4, 8, 17, "random_lr4_a"),
        (4, 10, 23, "random_lr4_b"),
        (5, 12, 31, "random_lr5_a"),
        (5, 14, 37, "random_lr5_b"),
        (6, 16, 41, "random_lr6_a"),
    ]
    for n, depth_hint, seed, name in random_specs:
        b[name] = random_linear_reversible_benchmark(n, depth_hint, seed=seed, name=name)

    return b


def random_linear_reversible_benchmark(
    n: int,
    depth_hint: int,
    seed: int,
    name: str,
) -> QuantumCircuit:
    """Generate a deterministic random CNOT-only linear reversible circuit."""
    rng = random.Random(seed)
    qc = QuantumCircuit(n, name=name)
    for _ in range(depth_hint):
        control, target = rng.sample(range(n), 2)
        qc.cx(control, target)
    return qc
