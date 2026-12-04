"""CLI: `python -m src.retrieval build` and `python -m src.retrieval search "<question>"`."""

from __future__ import annotations

import argparse

from .index import EXCLUDED_BY_DEFAULT, INDEX_DIR, SearchIndex, build_index


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m src.retrieval")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="chunk src/knowledge/ and build BM25 + bge-m3 index")
    b.add_argument("--bm25-only", action="store_true", help="skip embeddings (no model download)")
    c = sub.add_parser("check", help="does the search find the expected source for the text-set cases (CSS-53)?")
    c.add_argument("-k", type=int, default=5)
    s = sub.add_parser("search", help="print the top pieces for a question")
    s.add_argument("query")
    s.add_argument("-k", type=int, default=5)
    s.add_argument("--lang", choices=["de", "fr", "it"])
    s.add_argument("--include-samples", action="store_true", help="also rank the synthetic sample bills")
    a = p.parse_args()

    if a.cmd == "build":
        idx = build_index(with_embeddings=not a.bm25_only)
        kind = "BM25 + bge-m3" if idx.embeddings is not None else "BM25 only"
        print(f"{len(idx.chunks)} pieces from {len({c.source_id for c in idx.chunks})} sources, {kind}, saved to {INDEX_DIR}")
        return
    idx = SearchIndex.load()
    if a.cmd == "check":
        from .check import check

        found, total, misses = check(idx, a.k)
        print(f"{found}/{total} cases: an expected source is in the top {a.k}")
        for m in misses:
            print(f"  MISS {m['id']}: {m['input']}\n       expected {m['expected']}\n       got      {m['got']}")
        return
    if idx.embeddings is None:
        print("(no embeddings in this index: BM25 only)")
    for n, h in enumerate(idx.search(a.query, a.k, a.lang, frozenset() if a.include_samples else EXCLUDED_BY_DEFAULT), start=1):
        c = h.chunk
        print(f"{n}. [{h.score:.4f}] bm25={h.bm25_rank} dense={h.dense_rank}  {c.source_id} · {c.heading or '(intro)'}")
        print(f"   {c.url}")
        print(f"   {c.text[:160].replace(chr(10), ' ')}…")


if __name__ == "__main__":
    main()
