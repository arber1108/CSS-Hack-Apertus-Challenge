"""Embeddings with bge-m3 (BAAI/bge-m3, MIT licence, open weights, runs on our side).

The model is loaded lazily and only here, so BM25 and the tests work without it. No external API:
the weights are downloaded once from Hugging Face (or read from `EMBED_MODEL=<local path>`).
"""

from __future__ import annotations

import os
from typing import Protocol

import numpy as np

MODEL_NAME = "BAAI/bge-m3"


class Embedder(Protocol):
    name: str

    def encode(self, texts: list[str]) -> np.ndarray:
        """Unit-length vectors, shape (len(texts), dim)."""
        ...


class BgeM3Embedder:
    def __init__(self, model: str | None = None):
        self.name = model or os.environ.get("EMBED_MODEL") or MODEL_NAME
        self._model = None

    def encode(self, texts: list[str]) -> np.ndarray:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as e:  # pragma: no cover
                raise SystemExit(
                    "bge-m3 needs sentence-transformers: run with `uv run --group search ...`"
                ) from e
            self._model = SentenceTransformer(self.name)
            self._model.max_seq_length = 512
        vectors = self._model.encode(texts, normalize_embeddings=True, batch_size=16, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)
