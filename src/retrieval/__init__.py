"""Hybrid search over the knowledge base (CSS-50): BM25 + bge-m3, merged with reciprocal rank fusion.

    uv run --group search python -m src.retrieval build            # one command builds the index
    uv run --group search python -m src.retrieval search "Was ist die Franchise?"

    from src.retrieval import search
    hits = search("Fraanchise höchi", k=5)   # list[Hit], each with source id, title, lang, url
"""

from .index import Hit, SearchIndex, build_index, search

__all__ = ["Hit", "SearchIndex", "build_index", "search"]
