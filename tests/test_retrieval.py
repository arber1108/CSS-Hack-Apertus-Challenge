"""Hybrid search (CSS-50): chunking, BM25, fusion, index with a fake embedder (no model download)."""

from __future__ import annotations

import numpy as np

from src.knowledge_base import Source, load_sources
from src.retrieval.analyzers import GermanAnalyzer, detect_lang
from src.retrieval.bm25 import BM25
from src.retrieval.chunking import chunk_source, chunk_sources
from src.retrieval.fusion import rrf
from src.retrieval.index import SearchIndex, build_index

PAGE = Source("p1", "Titel", "https://x.ch/p1", "de", "2026-12-04", "# Titel\n\nEinleitung ist lang genug für ein Stück Text hier.\n\n## Franchise\n\nDie ordentliche Franchise beträgt 300 Franken für Erwachsene.\n\n## Selbstbehalt\n\nDer Selbstbehalt beträgt 10 Prozent, höchstens 700 Franken pro Jahr.")


def test_chunks_keep_source_data():
    chunks = chunk_source(PAGE)
    assert [c.heading for c in chunks] == ["", "Franchise", "Selbstbehalt"]
    assert all((c.source_id, c.title, c.lang, c.url) == ("p1", "Titel", "de", "https://x.ch/p1") for c in chunks)
    assert len({c.chunk_id for c in chunks}) == 3


def test_long_section_is_split_and_nothing_lost():
    text = "\n\n".join(f"Absatz {i} " + "wort " * 100 for i in range(10))
    chunks = chunk_source(Source("p2", "T", "", "de", "", "## A\n\n" + text), max_chars=1000)
    assert len(chunks) > 1 and all(len(c.text) <= 1100 for c in chunks)
    assert all(f"Absatz {i}" in "".join(c.text for c in chunks) for i in range(10))


def test_whole_knowledge_base_is_chunked():
    sources = load_sources()
    chunks = chunk_sources(sources)
    assert {c.source_id for c in chunks} == {s.id for s in sources}
    assert all(c.title and c.lang for c in chunks)


def test_german_analyzer_folds_and_stems():
    a = GermanAnalyzer()
    assert a.tokenize("Die Franchisen") == a.tokenize("franchise")
    assert a.tokenize("höchstens") == a.tokenize("hoechstens")


def test_detect_lang():
    assert detect_lang("Was ist die Franchise?") == "de"
    assert detect_lang("Quel est le montant de la franchise ?") == "fr"
    assert detect_lang("Franchise") is None


def test_bm25_ranks_matching_doc_first():
    bm = BM25([["franchis", "300"], ["selbstbehalt", "700"], ["notfall"]])
    s = bm.scores(["selbstbehalt"])
    assert s.index(max(s)) == 1 and s[2] == 0


def test_rrf_prefers_items_in_both_rankings():
    assert rrf([[1, 2, 3], [3, 4, 1]])[0][0] == 1
    assert rrf([[5], []]) == [(5, 1 / 61)]


class FakeEmbedder:
    """'Fraanchise' (typo) shares no BM25 term with the page, but this fake maps it near it."""

    name = "fake"

    def encode(self, texts):
        out = []
        for t in texts:
            low = t.lower()
            out.append([1.0 if ("franchise" in low or "fraanchise" in low) else 0.0, 1.0 if "selbstbehalt" in low else 0.0])
        v = np.array(out, dtype=np.float32) + 1e-3
        return v / np.linalg.norm(v, axis=1, keepdims=True)


def test_hybrid_finds_misspelled_word_and_returns_source():
    chunks = chunk_source(PAGE)
    emb = FakeEmbedder()
    idx = SearchIndex(chunks, emb.encode([c.search_text() for c in chunks]), emb)
    hits = idx.search("Fraanchise", k=2)
    assert hits[0].chunk.heading == "Franchise"
    assert hits[0].bm25_rank is None and hits[0].dense_rank == 1
    assert hits[0].source == {"id": "p1", "title": "Titel", "lang": "de", "url": "https://x.ch/p1", "heading": "Franchise"}


def test_build_save_load_roundtrip(tmp_path):
    emb = FakeEmbedder()
    build_index(tmp_path, embedder=emb)
    loaded = SearchIndex.load(tmp_path, embedder=emb)
    assert loaded.embeddings is not None and len(loaded.chunks) == loaded.embeddings.shape[0]
    hit = loaded.search("Wie hoch ist der Selbstbehalt?", k=1)[0]
    assert hit.chunk.source_id and hit.chunk.url.startswith("http") or hit.chunk.url == ""


def test_bm25_only_index_works(tmp_path):
    idx = build_index(tmp_path, with_embeddings=False)
    hits = idx.search("Was ist die Franchise?", k=3)
    assert hits and all(h.chunk.lang == "de" for h in hits)


def test_sample_bills_are_not_ranked_by_default(tmp_path):
    idx = build_index(tmp_path, with_embeddings=False)
    q = "Franchise Selbstbehalt Konsultation Beispiel Anna Rechnung"
    assert all(h.chunk.source_id != "challenge-sample-bills" for h in idx.search(q, k=10))
    assert any(h.chunk.source_id == "challenge-sample-bills" for h in idx.search(q, k=10, exclude=frozenset()))


def test_check_runs_over_the_text_set(tmp_path):
    from src.retrieval.check import check

    found, total, misses = check(build_index(tmp_path, with_embeddings=False), k=5)
    assert total > 30 and found + len(misses) == total
    assert all(m["expected"] and "id" in m for m in misses)
