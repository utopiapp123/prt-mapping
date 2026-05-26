"""Small exact search over hardware-legal CNOT actions."""

from __future__ import annotations

from collections import deque
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .gf2 import CX, Matrix, apply_cx_to_matrix, identity_matrix


def reconstruct_path(
    parent: Dict[Matrix, Tuple[Optional[Matrix], Optional[CX]]],
    target: Matrix,
) -> List[CX]:
    out: List[CX] = []
    cur = target
    while True:
        prev, action = parent[cur]
        if prev is None:
            break
        assert action is not None
        out.append(action)
        cur = prev
    out.reverse()
    return out


def bfs_synthesize_legal_cnot(
    target_matrix: Matrix,
    n: int,
    legal_actions: Sequence[CX],
    max_depth: int,
) -> Optional[List[CX]]:
    candidate = _bfs_synthesize_legal_cnot_cached(
        target_matrix=target_matrix,
        n=n,
        legal_actions=tuple(legal_actions),
        max_depth=max_depth,
    )
    return None if candidate is None else list(candidate)


@lru_cache(maxsize=50000)
def _bfs_synthesize_legal_cnot_cached(
    target_matrix: Matrix,
    n: int,
    legal_actions: Tuple[CX, ...],
    max_depth: int,
) -> Optional[Tuple[CX, ...]]:
    """Find a shortest legal CNOT sequence up to max_depth.

    The state is the current GF(2) matrix. The action set is restricted to
    hardware-legal directed CX gates.
    """
    start = identity_matrix(n)
    if start == target_matrix:
        return []

    q = deque([start])
    depth = {start: 0}
    parent: Dict[Matrix, Tuple[Optional[Matrix], Optional[CX]]] = {start: (None, None)}

    while q:
        cur = q.popleft()
        d = depth[cur]
        if d >= max_depth:
            continue
        for c, t in legal_actions:
            nxt = apply_cx_to_matrix(cur, c, t)
            if nxt in parent:
                continue
            parent[nxt] = (cur, (c, t))
            depth[nxt] = d + 1
            if nxt == target_matrix:
                return tuple(reconstruct_path(parent, nxt))
            q.append(nxt)
    return None
