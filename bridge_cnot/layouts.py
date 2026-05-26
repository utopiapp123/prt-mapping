"""Helpers for working with fixed logical-to-physical layouts."""

from __future__ import annotations

from typing import Iterable, Optional, Sequence, Tuple

from .gf2 import CX

Layout = Tuple[int, ...]


def infer_physical_qubits(edges: Iterable[CX], fallback: int = 0) -> int:
    highest = -1
    for u, v in edges:
        highest = max(highest, u, v)
    return max(fallback, highest + 1)


def normalize_layout(
    layout: Optional[Sequence[int]],
    logical_qubits: int,
    physical_qubits: Optional[int] = None,
) -> Layout:
    if layout is None:
        normalized = tuple(range(logical_qubits))
    else:
        normalized = tuple(int(q) for q in layout)

    if len(normalized) != logical_qubits:
        raise ValueError(
            f"Layout length must match the logical qubit count: "
            f"got len(layout)={len(normalized)} for {logical_qubits} logical qubits."
        )
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"Layout must be injective; got duplicates in {normalized}.")
    if any(q < 0 for q in normalized):
        raise ValueError(f"Layout entries must be non-negative; got {normalized}.")
    if physical_qubits is not None and any(q >= physical_qubits for q in normalized):
        raise ValueError(
            f"Layout {normalized} does not fit on a {physical_qubits}-qubit device."
        )
    return normalized


def map_sequence_to_physical(seq: Sequence[CX], layout: Sequence[int]) -> list[CX]:
    return [(layout[control], layout[target]) for control, target in seq]


def format_layout(layout: Optional[Sequence[int]]) -> str:
    if layout is None:
        return "identity"
    return ",".join(str(q) for q in layout)
