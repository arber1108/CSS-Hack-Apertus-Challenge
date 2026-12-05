"""CSS-37: the answer JSON lists its sources (title + link) for the UI."""

import json

from src.sources import INDEX_FILE, cite


def test_cited_ids_become_title_and_link_in_citation_order():
    sources = cite(["law-kvg-art-64", "bag-kostenbeteiligung"])
    assert [s["id"] for s in sources] == ["law-kvg-art-64", "bag-kostenbeteiligung"]
    assert sources[1]["title"].startswith("Krankenversicherung: Kostenbeteiligung")
    assert sources[1]["url"].startswith("https://www.bag.admin.ch/")
    assert sources[1]["retrieved_at"]


def test_unknown_ids_are_dropped_and_duplicates_listed_once():
    sources = cite(["invented-source", "bag-kostenbeteiligung", "bag-kostenbeteiligung"])
    assert [s["id"] for s in sources] == ["bag-kostenbeteiligung"]
    assert cite([]) == []


def test_repo_file_sources_have_no_link():
    (bills,) = cite(["challenge-sample-bills"])
    assert bills["url"] is None
    assert bills["title"]


def test_every_knowledge_source_can_be_cited_with_a_title():
    ids = [e["id"] for e in json.loads(INDEX_FILE.read_text(encoding="utf-8"))]
    sources = cite(ids)
    assert len(sources) == len(ids)
    assert all(s["title"] for s in sources)
    without_web_link = {s["id"] for s in sources if s["url"] is None}
    assert without_web_link == {"challenge-sample-bills", "challenge-upload-amounts"}
