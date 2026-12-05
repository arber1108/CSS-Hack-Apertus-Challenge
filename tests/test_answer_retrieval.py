"""CSS-51: the answer prompt gets the top pieces instead of the whole knowledge base (flag RETRIEVAL)."""

from __future__ import annotations

import pytest

from src import answer
from src.retrieval import context
from src.retrieval.index import build_index


@pytest.fixture()
def index(tmp_path, monkeypatch):
    idx = build_index(tmp_path, with_embeddings=False)
    monkeypatch.setattr(context, "_index", lambda: idx)
    monkeypatch.setattr(context, "_pieces", lambda: {c.chunk_id: c for c in idx.chunks})
    return idx


def test_off_keeps_full_context(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "off")
    ids, pieces = answer.select_context("Was ist die Franchise?", "de")
    assert pieces == () and ids == answer.select_sources("Was ist die Franchise?", "de")


def test_on_gives_pieces_and_a_much_smaller_prompt(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "on")
    q = "Was ist die Franchise?"
    ids, pieces = answer.select_context(q, "de")
    assert 1 <= len(pieces) <= 5 and set(answer._ALWAYS) <= set(ids)
    full = answer._system_prompt(tuple(answer.select_sources(q, "de")))
    small = answer._system_prompt(tuple(ids), pieces)
    assert len(small) < len(full)
    assert '<source id="' in small and all(f'id="{i}"' in small for i in answer._ALWAYS)


def test_language_of_the_caller_decides(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "on")
    _, pieces = answer.select_context("Quel est le montant de la franchise ?", "fr")
    assert pieces and all(p.split("#")[0] in {c.source_id for c in index.chunks if c.lang == "fr"} for p in pieces)


def test_unknown_language_falls_back_to_german(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "on")
    _, pieces = answer.select_context("Franchise Selbstbehalt", "en")
    assert pieces and all(p.split("#")[0] in {c.source_id for c in index.chunks if c.lang == "de"} for p in pieces)


def test_missing_index_falls_back_to_full_context(monkeypatch):
    monkeypatch.setenv("RETRIEVAL", "on")
    monkeypatch.setattr(context, "_index", lambda: None)
    ids, pieces = answer.select_context("Was ist die Franchise?", "de")
    assert pieces == () and ids == answer.select_sources("Was ist die Franchise?", "de")


def test_on_by_default(monkeypatch, index):
    monkeypatch.delenv("RETRIEVAL", raising=False)
    _, pieces = answer.select_context("Was ist die Franchise?", "de")
    assert pieces


def test_warm_up_loads_the_index_once(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "on")
    assert context.warm_up() is True
    monkeypatch.setenv("RETRIEVAL", "off")
    assert context.warm_up() is False


def test_core_page_and_short_pages_go_in_whole(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "on")
    ids, pieces = answer.select_context("Gibt es eine Obergrenze beim Selbstbehalt im Jahr?", "de")
    assert answer._CORE["de"] in ids
    prompt = answer._system_prompt(tuple(ids), pieces)
    core = next(s for s in answer._sources() if s.id == answer._CORE["de"])
    assert core.text in prompt  # whole page, incl. the 40 % rule for medicines
    for lang, sid in answer._CORE.items():
        ids_l, _ = answer.select_context("Franchise", lang)
        assert sid in ids_l


def test_sources_in_the_prompt_keep_the_full_context_order(monkeypatch, index):
    import re

    monkeypatch.setenv("RETRIEVAL", "on")
    ids, pieces = answer.select_context("Gibt es eine Obergrenze beim Selbstbehalt im Jahr?", "de")
    prompt = answer._system_prompt(tuple(ids), pieces)
    order = re.findall(r'<source id="([^"]+)"', prompt)
    assert order == sorted(order) and len(order) == len(set(order))
    assert order.index(answer._CORE["de"]) < order.index("law-kvg-art-64")


def test_topic_page_goes_in_whole_even_when_the_search_misses_it(monkeypatch, index):
    # t088: the search did not find bag-zusatzversicherungen, so "keine Aufnahmepflicht" was missing (CSS-76).
    monkeypatch.setenv("RETRIEVAL", "on")
    q = "Mues mi e Krankekasse für d Zuesatzversicherig ufneh, au wenn i scho krank bi?"
    monkeypatch.setattr(context, "retrieve", lambda text, lang: ("bag-kostenbeteiligung#0",))
    ids, pieces = answer.select_context(q, "de")
    assert "bag-zusatzversicherungen" in ids and "bag-fr-assurances-complementaires" not in ids
    prompt = answer._system_prompt(tuple(ids), pieces)
    assert "keine Aufnahmepflicht" in prompt


def test_topic_page_only_when_its_words_match(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "on")
    ids, _ = answer.select_context("Was ist die Franchise?", "de")
    assert not answer._TOPIC_PAGES & set(ids)


@pytest.mark.parametrize("lang, contact", [("de", "css-kontakt-medizinischer-rat"), ("fr", "css-fr-contact"),
                                           ("it", "css-it-contatto")])
def test_contact_page_is_always_allowed(monkeypatch, index, lang, contact):
    # A19, t099: a handover cites the contact page; with retrieval it was not in the allowed IDs (C-SRC).
    monkeypatch.setenv("RETRIEVAL", "on")
    monkeypatch.setattr(context, "retrieve", lambda text, lang: (answer._CORE[lang] + "#0",))
    ids, pieces = answer.select_context("Franchise", lang)
    assert pieces and contact in ids
