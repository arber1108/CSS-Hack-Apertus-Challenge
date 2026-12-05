"""Every page in src/knowledge/ against its own checksum, index.json and the build lists (CSS-179).

The CSS-24 audit found four scraped pages whose sha256 no longer matched their text and three hand-made
pages the build did not know. Nothing tested that, so it went unnoticed. These tests recompute what
scripts/build_knowledge.py records, offline:

- a scraped page (format html or pdf) is never edited by hand: its `sha256` is the hash of the text the
  script extracted, so a hand edit fails here. A page that needs hand edits moves to CURATED.
- `sha256` has one meaning: only scraped pages carry it. A hand-made page that records the hash of the file it
  was copied from calls it `pdf_sha256` (bag-ipv-kantonale-stellen).
- index.json says the same as the front matter of every page, so a build does not change it.
- every page is either in scripts/knowledge_urls.txt (scraped) or in CURATED (by hand), so a build keeps it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts import build_knowledge as bk

KNOWLEDGE = Path("src/knowledge")
PAGES = sorted(KNOWLEDGE.glob("*.md"))
INDEX = {e["id"]: e for e in json.loads((KNOWLEDGE / "index.json").read_text(encoding="utf-8"))}
SCRAPED = [p for p in PAGES if bk.read_page(p)[0].get("format") in {"html", "pdf"}]


@pytest.mark.parametrize("path", SCRAPED, ids=lambda p: p.stem)
def test_scraped_page_matches_its_checksum(path):
    fields, text = bk.read_page(path)
    assert bk.render(fields, text) == path.read_text(encoding="utf-8"), "read_page is not the inverse of render"
    assert fields["sha256"] == bk.text_hash(text), (
        f"{path.name} was edited by hand after the build. Move it to CURATED in scripts/build_knowledge.py "
        f"(format \"manual\", a note on the edit, out of knowledge_urls.txt) or rebuild it with "
        f"`uv run scripts/build_knowledge.py --only {path.stem} --force`"
    )
    assert INDEX[path.stem]["sha256"] == fields["sha256"]
    assert INDEX[path.stem]["chars"] == str(len(text))


def test_only_scraped_pages_carry_sha256():
    for path in PAGES:
        fields, _ = bk.read_page(path)
        if fields.get("format") not in {"html", "pdf"}:
            assert "sha256" not in fields, f"{path.name}: a hand-made page names the hash of its source file pdf_sha256"
    for pdf_hash in (bk.read_page(p)[0].get("pdf_sha256") for p in PAGES):
        assert pdf_hash is None or re.fullmatch(r"[0-9a-f]{16}", pdf_hash)


@pytest.mark.parametrize("path", PAGES, ids=lambda p: p.stem)
def test_index_says_what_the_front_matter_says(path):
    fields, _ = bk.read_page(path)
    entry = dict(INDEX[path.stem])
    assert entry.pop("file") == path.name
    entry.pop("chars", None)  # written by the build for scraped pages only
    assert entry == fields
    assert list(entry) == list(fields), "same key order as the front matter (the build copies it)"


def test_index_has_no_page_without_a_file():
    assert set(INDEX) == {p.stem for p in PAGES}


def test_every_page_is_scraped_or_curated():
    listed = {s["id"] for s in bk.load_url_list()}
    curated = {c["id"] for c in bk.CURATED}
    for path in PAGES:
        fmt = bk.read_page(path)[0].get("format")
        if fmt in {"html", "pdf"}:
            assert path.stem in listed, f"{path.name} is scraped but not in knowledge_urls.txt"
        else:
            assert path.stem in curated, f"{path.name} is made by hand ({fmt}) but not in CURATED"


@pytest.mark.parametrize("path", PAGES, ids=lambda p: p.stem)
def test_url_is_https_or_files_in_this_repo(path):
    """A page made from files in this repo (the synthetic challenge bills) names their paths as url."""
    url = bk.read_page(path)[0]["url"]
    if url.startswith("https://"):
        return
    for part in url.split(","):
        assert Path(part.strip()).is_file(), f"{path.name}: url {part.strip()!r} is neither https nor a repo file"


@pytest.mark.parametrize("path", PAGES, ids=lambda p: p.stem)
def test_page_text_has_no_inline_html_and_no_bare_id_heading(path):
    fields, text = bk.read_page(path)
    assert not re.search(r"</?(?:sup|sub|span|div|br|p)\b[^>]*>", text, re.I), f"{path.name}: raw HTML tag"
    body = path.read_text(encoding="utf-8").split("\n---\n", 1)[1]
    assert f"\n# {path.stem}\n" not in body, f"{path.name}: top heading is the bare id, not the title"


def test_source_catalogue_lists_every_page():
    """docs/knowledge-sources.md has a row for every page (the audit found 22 of 46)."""
    catalogue = Path("docs/knowledge-sources.md").read_text(encoding="utf-8")
    missing = [p.stem for p in PAGES if f"`{p.stem}`" not in catalogue]
    assert not missing, f"add these pages to the table in docs/knowledge-sources.md: {missing}"
