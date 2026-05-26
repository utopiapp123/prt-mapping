"""Qiskit SABRE baseline helpers."""

from __future__ import annotations

from typing import Sequence, Tuple

from qiskit import QuantumCircuit, transpile
from qiskit.transpiler import CouplingMap

from .layouts import infer_physical_qubits, normalize_layout

CX = Tuple[int, int]


def sabre_baseline(
    qc: QuantumCircuit,
    edges: Sequence[CX],
    seed: int = 7,
    mode: str = "fixed",
    initial_layout: Sequence[int] | None = None,
) -> QuantumCircuit:
    """Run Qiskit SABRE baseline.

    mode="fixed": keep the given initial layout, then route with SABRE.
    mode="auto": let SABRE choose layout and route.
    """
    coupling_map = CouplingMap(list(edges))
    kwargs = dict(
        coupling_map=coupling_map,
        routing_method="sabre",
        seed_transpiler=seed,
        optimization_level=0,
        basis_gates=["cx", "h", "x", "sx", "rz"],
    )
    if mode == "fixed":
        physical_qubits = infer_physical_qubits(edges, fallback=qc.num_qubits)
        kwargs["initial_layout"] = list(
            normalize_layout(initial_layout, qc.num_qubits, physical_qubits=physical_qubits)
        )
    elif mode == "auto":
        kwargs["layout_method"] = "sabre"
    else:
        raise ValueError("mode must be 'fixed' or 'auto'")
    return transpile(qc, **kwargs)
