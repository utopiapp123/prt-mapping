"""GF(2) matrix utilities for CNOT-only circuits.

A CNOT-only circuit on n qubits represents an invertible linear transform over GF(2).
We represent an n x n binary matrix as a tuple of integer row bitmasks.
Row i says which input variables contribute to output variable i.
"""

from __future__ import annotations

from typing import Iterable, List, Tuple

CX = Tuple[int, int]
Matrix = Tuple[int, ...]


def identity_matrix(n: int) -> Matrix:
    return tuple(1 << i for i in range(n))


def apply_cx_to_matrix(mat: Matrix, control: int, target: int) -> Matrix:
    """Apply CX(control, target) to a GF(2) transform matrix.

    In row representation, CX(c,t) performs row[t] ^= row[c].
    """
    rows = list(mat)
    rows[target] ^= rows[control]
    return tuple(rows)


def matrix_of_sequence(seq: Iterable[CX], n: int) -> Matrix:
    mat = identity_matrix(n)
    for control, target in seq:
        mat = apply_cx_to_matrix(mat, control, target)
    return mat


def equivalent(seq_a: Iterable[CX], seq_b: Iterable[CX], n: int) -> bool:
    return matrix_of_sequence(seq_a, n) == matrix_of_sequence(seq_b, n)


def matrix_to_pretty_str(mat: Matrix, n: int) -> str:
    lines: List[str] = []
    for row in mat:
        lines.append("".join("1" if row & (1 << j) else "0" for j in range(n)))
    return "\n".join(lines)
