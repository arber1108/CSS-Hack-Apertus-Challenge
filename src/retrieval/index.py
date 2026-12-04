"""Build, save, load and query the hybrid index."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from src.knowledge_base import load_sources

from .analyzers import analyzer_for, detect_lang
from .bm25 import BM25
from .chunking import Chunk, chunk_sources
from .embedder import BgeM3Embedder, Embedder
from .fusion import rrf

INDEX_DIR = Path(os.environ.get("SEARCH_INDEX_DIR", Path(__file__).parents[2] / ".search_index"))
# Not ranked by default: example documents, not answers to a question. The answer step adds them itself
# when a bill is the topic (src/answer.py `_ALWAYS`); a general "what is a Franchise" must not cite them.
EXCLUDED_BY_DEFAULT = frozenset({"challenge-sample-bills"})
CANDIDATES = 20  # how deep each of the two rankings goes before they are merged


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float  # fused RRF score (higher is better)
    bm25_rank: int | None  # 1-based rank in each single ranking, None = not in its top candidates
    dense_rank: int | None

    @property
    def source(self) -> dict:
        c = self.chunk
        return {"id": c.source_id, "title": c.title, "lang": c.lang, "url": c.url, "heading": c.heading}


class SearchIndex:
    def __init__(self, chunks: list[Chunk], embeddings: np.ndarray | None = None, embedder: Embedder | None = None):
        self.chunks = chunks
        self.embeddings = embeddings
        self.embedder = embedder
        self._tokens = [analyzer_for(c.lang).tokenize(c.search_text()) for c in chunks]
        self._bm25 = BM25(self._tokens)

    def search(
        self, query: str, k: int = 5, lang: str | None = None, exclude: frozenset[str] = EXCLUDED_BY_DEFAULT
    ) -> list[Hit]:
        """Top-k pieces for the question. `lang` limits the result to pages of that language;
        `exclude` lists source ids that are never returned (pass `frozenset()` to rank everything)."""
        allowed = [i for i, c in enumerate(self.chunks) if (lang is None or c.lang == lang) and c.source_id not in exclude]
        # The question is analysed once per language so that a German question can still hit
        # French pages by exact terms (numbers, "CHF", "144"); bge-m3 handles the cross-language part.
        # The keyword half prefers pages in the language of the question (same idea as passing only
        # the caller's language to Apertus); the embedding half stays cross-language.
        query_lang = lang or detect_lang(query)
        bm = [0.0] * len(self.chunks)
        for lg in {c.lang for c in self.chunks}:
            if query_lang and lg != query_lang:
                continue
            q = analyzer_for(lg).tokenize(query)
            for i, s in enumerate(self._bm25.scores(q)):
                if self.chunks[i].lang == lg:
                    bm[i] = s
        bm_rank = [i for i in sorted(allowed, key=lambda i: -bm[i]) if bm[i] > 0][:CANDIDATES]
        rankings = [bm_rank]
        dense_rank: list[int] = []
        if self.embeddings is not None and self.embedder is not None:
            sims = self.embeddings @ self.embedder.encode([query])[0]
            dense_rank = sorted(allowed, key=lambda i: -sims[i])[:CANDIDATES]
            rankings.append(dense_rank)
        return [
            Hit(
                self.chunks[i],
                score,
                bm_rank.index(i) + 1 if i in bm_rank else None,
                dense_rank.index(i) + 1 if i in dense_rank else None,
            )
            for i, score in rrf(rankings)[:k]
        ]

    # -- persistence -------------------------------------------------------------------------
    def save(self, directory: Path = INDEX_DIR) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "chunks.json").write_text(
            json.dumps([asdict(c) for c in self.chunks], ensure_ascii=False, indent=1), encoding="utf-8"
        )
        if self.embeddings is not None:
            np.save(directory / "embeddings.npy", self.embeddings)
            (directory / "model.txt").write_text(self.embedder.name if self.embedder else "", encoding="utf-8")

    @classmethod
    def load(cls, directory: Path = INDEX_DIR, embedder: Embedder | None = None) -> SearchIndex:
        chunks_file = directory / "chunks.json"
        if not chunks_file.exists():
            raise FileNotFoundError(f"No index in {directory}. Build it: uv run --group search python -m src.retrieval build")
        chunks = [Chunk(**c) for c in json.loads(chunks_file.read_text(encoding="utf-8"))]
        emb_file = directory / "embeddings.npy"
        embeddings = np.load(emb_file) if emb_file.exists() else None
        if embeddings is not None and embedder is None:
            embedder = BgeM3Embedder((directory / "model.txt").read_text(encoding="utf-8").strip() or None)
        return cls(chunks, embeddings, embedder)


def build_index(
    directory: Path = INDEX_DIR, embedder: Embedder | None = None, with_embeddings: bool = True, knowledge_dir: Path | None = None
) -> SearchIndex:
    sources = load_sources(knowledge_dir) if knowledge_dir else load_sources()
    chunks = chunk_sources(sources)
    embeddings = None
    if with_embeddings:
        embedder = embedder or BgeM3Embedder()
        embeddings = embedder.encode([c.search_text() for c in chunks])
    index = SearchIndex(chunks, embeddings, embedder if with_embeddings else None)
    index.save(directory)
    return index


_cached: SearchIndex | None = None


def search(query: str, k: int = 5, lang: str | None = None, exclude: frozenset[str] = EXCLUDED_BY_DEFAULT) -> list[Hit]:
    """Search the index in INDEX_DIR (loaded once per process)."""
    global _cached
    if _cached is None:
        _cached = SearchIndex.load()
    return _cached.search(query, k, lang, exclude)
