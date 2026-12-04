"""Merge several rankings into one (reciprocal rank fusion)."""

from __future__ import annotations

from collections.abc import Sequence

RRF_K = 60  # standard constant from the RRF paper; damps the weight of the very top ranks


def rrf(rankings: Sequence[Sequence[int]], k: int = RRF_K) -> list[tuple[int, float]]:
    """Each ranking is a list of item ids, best first. Returns (id, score), best first."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
