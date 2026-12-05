"""CSS-52: what a caller says never reaches the knowledge base or the search index."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from types import SimpleNamespace

from src import answer
from src.knowledge_base import KNOWLEDGE_DIR
from src.retrieval import context
from src.retrieval.index import SearchIndex, build_index

SRC = Path(answer.__file__).parent
SECRET = "Zebrastreifen-4711-Muster"


def _snapshot(*dirs: Path) -> dict[str, str]:
    return {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for d in dirs
        for p in sorted(d.rglob("*"))
        if p.is_file()
    }


def test_search_is_read_only(tmp_path):
    idx = build_index(tmp_path, with_embeddings=False)
    before_chunks, before_files = list(idx.chunks), _snapshot(tmp_path)
    idx.search(f"Franchise {SECRET}", k=5)
    assert idx.chunks == before_chunks and _snapshot(tmp_path) == before_files
    assert not any(hasattr(SearchIndex, name) for name in ("add", "append", "insert", "update"))


def test_answer_with_retrieval_writes_nothing(tmp_path, monkeypatch):
    idx = build_index(tmp_path, with_embeddings=False)
    monkeypatch.setenv("RETRIEVAL", "on")
    monkeypatch.setattr(context, "_index", lambda: idx)
    monkeypatch.setattr(context, "_pieces", lambda: {c.chunk_id: c for c in idx.chunks})
    before = _snapshot(KNOWLEDGE_DIR, tmp_path)

    def llm(messages, schema, fast):
        if fast:
            return {"needs_calculation": False, "bill": None, "deductible": None}
        return {"answer_text": "Die Franchise ist ein Betrag pro Jahr.", "sources": ["bag-kostenbeteiligung"],
                "assumptions": [], "uncertainty": None, "not_covered": False}

    router = lambda text, history=None: SimpleNamespace(label="answer", abstain=False, confidence=0.9)  # noqa: E731
    answer.respond(f"Was ist eine Franchise? {SECRET}", "de", llm=llm, router=router)

    assert _snapshot(KNOWLEDGE_DIR, tmp_path) == before
    assert all(SECRET not in c.text for c in idx.chunks)


def test_only_known_code_writes_files():
    """No module on the answer path writes files. Writers: eval/report tools and the index build."""
    allowed = {"answer_eval.py", "audio_eval.py", "guardrail_eval.py", "testset.py", "evaluation.py", "audio.py", "testset_router.py", "index.py", "smalltalk_eval.py"}
    writers = {
        p.name
        for p in SRC.rglob("*.py")
        if re.search(r"write_text|write_bytes|np\.save|open\([^)]*[\"'][wax]", p.read_text(encoding="utf-8"))
    }
    assert writers <= allowed, f"new file writer in src/: {sorted(writers - allowed)}"
    # the index is written only by build_index(), which reads src/knowledge/ and nothing else
    index_src = (SRC / "retrieval" / "index.py").read_text(encoding="utf-8")
    assert index_src.count("def save") == 1 and "def build_index" in index_src
    for name in ("answer.py", "api/main.py"):
        text = (SRC / name).read_text(encoding="utf-8")
        assert "build_index" not in text and "SearchIndex(" not in text
