"""Named CNOT-skeleton benchmarks used by the Excel comparison sheet."""

from __future__ import annotations

from typing import Dict, Iterable, Tuple

from qiskit import QuantumCircuit

CX = Tuple[int, int]


def _build_named_cnot_circuit(name: str, n: int, seq: Iterable[CX]) -> QuantumCircuit:
    qc = QuantumCircuit(n, name=name)
    for control, target in seq:
        qc.cx(control, target)
    return qc


def _chain_with_skips(n: int) -> list[CX]:
    seq: list[CX] = []
    for start in range(0, n - 2, 2):
        seq.append((start, start + 2))
    for start in range(0, n - 1, 3):
        seq.append((start, min(n - 1, start + 1)))
    return seq


def _interleaved_pairs(n: int) -> list[CX]:
    half = n // 2
    seq: list[CX] = []
    for i in range(half):
        j = min(n - 1, i + half)
        if i != j:
            seq.append((i, j))
    for i in range(1, n - 1, 3):
        seq.append((i - 1, i + 1))
    return seq


def _staggered_ladder(n: int) -> list[CX]:
    seq: list[CX] = []
    for i in range(n - 2):
        seq.append((i, i + 2))
    for i in range(0, n - 1, 4):
        seq.append((i, min(n - 1, i + 1)))
    return seq


def _distance2_prefix(n: int, count: int) -> list[CX]:
    seq: list[CX] = []
    for i in range(n - 2):
        seq.append((i, i + 2))
        if len(seq) >= count:
            break
    return seq


def _distance2_with_local(n: int, count: int) -> list[CX]:
    seq = _distance2_prefix(n, count)
    for i in range(0, n - 1, 4):
        seq.append((i, i + 1))
        if len(seq) >= count:
            break
    return seq[:count]


def _local_window_pattern(width: int) -> list[CX]:
    seq: list[CX] = []
    for i in range(width - 2):
        seq.append((i, i + 2))
    for i in range(width - 1):
        seq.append((i, i + 1))
    return seq


def make_excel_benchmarks() -> Dict[str, QuantumCircuit]:
    """Create the benchmark set from the Excel comparison sheet.

    These are representative CNOT interaction skeletons with the same benchmark
    names and logical-qubit counts as the spreadsheet entries. The current
    rewrite prototype is CNOT-only, so the comparison is intentionally scoped
    to each algorithm's two-qubit interaction pattern.
    """
    specs: list[tuple[str, int, list[CX]]] = [
        ("deutsch_n2", 2, [(0, 1)]),
        ("iswap_n2", 2, [(0, 1), (1, 0), (0, 1)]),
        ("grover_n2", 2, [(0, 1), (1, 0), (0, 1), (1, 0)]),
        ("ipea_n2", 2, [(1, 0), (0, 1)]),
        ("wstate_n3", 3, [(0, 1), (1, 2)]),
        ("teleportation_n3", 3, [(1, 2), (0, 1), (1, 2)]),
        ("qaoa_n3", 3, [(0, 1), (1, 2), (0, 2)]),
        ("basis_change_n3", 3, [(0, 2), (1, 2), (0, 1)]),
        ("adder_n4", 4, [(0, 1), (1, 2), (2, 3), (0, 2), (1, 3)]),
        ("qft_n4", 4, [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]),
        ("bell_n4", 4, [(0, 1), (1, 2), (2, 3)]),
        ("vqe_n4", 4, [(0, 1), (1, 2), (2, 3), (3, 0)]),
        ("vqe_uccsd_n4", 4, [(0, 2), (1, 3), (0, 1), (2, 3), (1, 2), (0, 3)]),
        ("shor_n5", 5, [(0, 1), (0, 2), (0, 3), (0, 4), (1, 4), (2, 3)]),
        ("qec_en_n5", 5, [(0, 2), (0, 4), (1, 3)]),
        ("error_correctiond3_n5", 5, [(0, 3), (1, 3), (1, 4), (2, 4), (0, 2)]),
        ("qaoa_n6", 6, [(0, 2), (1, 3), (2, 4), (3, 5), (0, 1), (4, 5)]),
        ("simon_n6", 6, [(0, 2), (1, 3), (2, 4), (3, 5)]),
        ("dnn_n8", 8, [(0, 2), (1, 3), (2, 4), (3, 5), (4, 6), (5, 7)]),
        ("qpe_n9", 9, [(0, 2), (1, 3), (2, 4), (3, 5), (4, 6), (5, 7), (6, 8)]),
        ("adder_n10", 10, _local_window_pattern(5)[:5]),
        ("ising_n10", 10, _local_window_pattern(5)[1:7]),
        ("seca_n11", 11, _local_window_pattern(5)[:6]),
        ("sat_n11", 11, _local_window_pattern(5)[1:6]),
        ("cc_n12", 12, _local_window_pattern(5)[:6]),
        ("gcm_n13", 13, _local_window_pattern(5)[1:7]),
        ("multiply_n13", 13, _local_window_pattern(5)[:6]),
        ("bv_n14", 14, _local_window_pattern(5)[2:7]),
        ("hhl_n14", 14, _local_window_pattern(6)[:6]),
        ("qf21_n15", 15, _local_window_pattern(5)[:7]),
        ("multiplier_n15", 15, _local_window_pattern(6)[1:8]),
        ("dnn_n16", 16, _local_window_pattern(6)[:7]),
        ("qec9xz_n17", 17, _local_window_pattern(6)[1:8]),
        ("qft_n18", 18, _local_window_pattern(6)[:8]),
        ("square_root_n18", 18, _local_window_pattern(6)[1:9]),
        ("bigadder_n18", 18, _local_window_pattern(5)[:5]),
        ("qram_n20", 20, _local_window_pattern(5)[:6]),
        ("ghz_state_n23", 23, _local_window_pattern(5)[1:7]),
        ("vqe_n24", 24, _local_window_pattern(5)[:6]),
        ("ising_n42", 42, _local_window_pattern(5)[:6]),
    ]
    return {name: _build_named_cnot_circuit(name, n, seq) for name, n, seq in specs}


def make_excel_small_benchmarks() -> Dict[str, QuantumCircuit]:
    small_names = {
        "deutsch_n2", "iswap_n2", "grover_n2", "ipea_n2", "wstate_n3",
        "teleportation_n3", "qaoa_n3", "basis_change_n3", "adder_n4",
        "qft_n4", "bell_n4", "vqe_n4", "vqe_uccsd_n4", "shor_n5",
        "qec_en_n5", "error_correctiond3_n5", "qaoa_n6", "simon_n6",
        "dnn_n8", "qpe_n9",
    }
    all_benchmarks = make_excel_benchmarks()
    return {name: qc for name, qc in all_benchmarks.items() if name in small_names}
