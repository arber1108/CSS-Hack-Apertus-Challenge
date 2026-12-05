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


# --- CSS-104: follow-up query and the main page in the prompt ----------------------------------
def test_short_follow_up_searches_with_the_previous_caller_turn():
    history = [{"role": "user", "content": "Franchise 300, Rechnung 1000, was zahle ich?"},
               {"role": "assistant", "content": "Sie zahlen 370 Franken."}]
    q = answer.search_query("Also zahlt die CSS meine Rechnung sicher, oder?", history)
    assert q == "Franchise 300, Rechnung 1000, was zahle ich? Also zahlt die CSS meine Rechnung sicher, oder?"


def test_full_question_keeps_its_own_words():
    history = [{"role": "user", "content": "Was ist eine Zusatzversicherung?"}]
    text = "Ich habe eine Franchise von 300 Franken und eine Rechnung von 800 Franken, was muss ich jetzt zahlen?"
    assert answer.search_query(text, history) == text
    assert answer.search_query("und wenn es 1500 sind?") == "und wenn es 1500 sind?"


def test_follow_up_query_drops_personal_data_of_earlier_turns():
    history = [{"role": "user", "content": "Meine Versichertennummer ist 756.1234.5678.97"}]
    assert "756" not in answer.search_query("und jetzt?", history)


def test_select_context_searches_with_the_history(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "on")
    seen = []
    monkeypatch.setattr(answer.retrieval, "retrieve", lambda q, lang: seen.append(q) or ())
    history = [{"role": "user", "content": "Franchise 300, Rechnung 1000"}]
    answer.select_context("und wenn es 1500 sind?", "de", history)
    assert seen == ["Franchise 300, Rechnung 1000 und wenn es 1500 sind?"]


@pytest.mark.parametrize(("q", "lang", "core"), [
    ("Franchise 500 Franken, Rechnung 800 Franken, noch nichts angerechnet. Wie viel übernimmt die Versicherung?",
     "de", "bag-kostenbeteiligung"),
    ("J'ai une franchise de 2000 francs et une facture de 3000 francs, rien payé cette année. Combien je paie ?",
     "fr", "bag-fr-participation-aux-couts"),
    ("My deductible is 300 francs and I got a bill of 1,000 francs. How much do I pay?", "en", "bag-kostenbeteiligung"),
])
def test_calculation_question_always_has_the_main_page_whole(monkeypatch, index, q, lang, core):
    monkeypatch.setenv("RETRIEVAL", "on")
    ids, pieces = answer.select_context(q, lang)
    assert pieces and core in ids
    prompt = answer._system_prompt(tuple(ids), pieces)
    page = next(s for s in answer._sources() if s.id == core)
    assert f'id="{core}"' in prompt and page.text.strip()[:200] in prompt


# --- CSS-176: the maternity exemption changes on 1 January 2027 --------------------------------------------
@pytest.mark.parametrize("text, lang, page", [
    ("Ich bin schwanger. Muss ich für die Kontrolluntersuchungen Franchise und Selbstbehalt zahlen?", "de", "bag-mutterschaft"),
    ("Je suis enceinte. Est-ce que je paie la franchise pour une grippe ?", "fr", "bag-fr-maternite"),
    ("Sono incinta, pago la franchigia?", "it", "bag-mutterschaft"),
    ("I am pregnant. Do I pay the deductible?", "en", "bag-mutterschaft"),
])
def test_pregnancy_question_gets_the_maternity_rule_pieces(monkeypatch, index, text, lang, page):
    monkeypatch.setenv("RETRIEVAL", "on")
    monkeypatch.setattr(context, "retrieve", lambda q, lg: (answer._CORE[answer.source_language(lg)] + "#0",))
    ids, pieces = answer.select_context(text, lang)
    assert page in ids
    rule = [p for p in pieces if p.startswith(page + "#")]
    assert rule, "the pieces with the two rules go in whatever the search ranked"
    prompt = answer._system_prompt(tuple(ids), pieces)
    if page == "bag-mutterschaft":
        assert "ab dem ersten Tag der Schwangerschaft" in prompt and "31. Dezember 2026" in prompt
    else:
        assert "premier jour de la grossesse" in prompt and "31 décembre 2026" in prompt


def test_other_questions_get_no_maternity_pieces(monkeypatch, index):
    monkeypatch.setenv("RETRIEVAL", "on")
    monkeypatch.setattr(context, "retrieve", lambda q, lg: ("bag-kostenbeteiligung#0",))
    for text in ("Was ist die Franchise?", "Ab welchem Geburtstag zahlt mein Kind eine Franchise?"):
        ids, pieces = answer.select_context(text, "de")
        assert "bag-mutterschaft" not in ids and not any(p.startswith("bag-mutterschaft#") for p in pieces), text


def test_full_context_has_the_maternity_page_for_italian_too(monkeypatch):
    monkeypatch.setenv("RETRIEVAL", "off")
    assert "bag-mutterschaft" in answer.select_sources("Sono incinta, pago la franchigia?", "it")
    assert "bag-mutterschaft" not in answer.select_sources("Quanto è la franchigia?", "it")
    assert "bag-fr-maternite" in answer.select_sources("Je suis enceinte, je paie la franchise ?", "fr")


def test_italian_prompt_has_the_bag_page_and_keeps_the_priminfo_faq(monkeypatch, index):
    """CSS-178: the Italian BAG page is the core page like DE/FR; the FAQ stays in whole (treatment date)."""
    monkeypatch.setenv("RETRIEVAL", "on")
    monkeypatch.setattr(context, "retrieve", lambda q, lg: ("notfall-it-144#0",))
    ids, pieces = answer.select_context("Quanto è la franchigia?", "it")
    assert {"bag-it-partecipazione-costi", "priminfo-it-faq-partecipazione-costi"} <= set(ids)
    prompt = answer._system_prompt(tuple(ids), pieces)
    for sid in ("bag-it-partecipazione-costi", "priminfo-it-faq-partecipazione-costi"):
        assert next(s for s in answer._sources() if s.id == sid).text in prompt


def test_language_keyed_source_maps_cite_pages_in_that_language():
    """CSS-178: a fixed reply or brief cites a page in the caller's language (English: German, CSS-77)."""
    from src import hospital

    lang_of = {s.id: s.lang for s in answer._sources()}
    maps = {"_CORE": answer._CORE, "_CORE_ALSO": answer._CORE_ALSO, "_MIXED_BILL_SOURCE": answer._MIXED_BILL_SOURCE,
            "_SWITCH_SOURCE": answer._SWITCH_SOURCE, "_ZUSATZ_SOURCE": answer._ZUSATZ_SOURCE,
            "_CONTACT_SOURCE": answer._CONTACT_SOURCE, "_MEDICAL_SOURCES": answer._MEDICAL_SOURCES,
            "_FRANCHISE_SOURCES": answer._FRANCHISE_SOURCES}
    for name, mapping in maps.items():
        for lang, ids in mapping.items():
            for sid in (ids,) if isinstance(ids, str) else ids:
                assert lang_of[sid] == answer.source_language(lang), (name, lang, sid)
    for lang, ids in hospital._NO_BILL_SOURCES.items():
        assert lang_of[ids[0]] == answer.source_language(lang), lang


@pytest.mark.parametrize("text, lang, page, words", [
    ("Ich hatte eine Fehlgeburt. Muss ich Franchise zahlen?", "de", "bag-mutterschaft", "Zusammenhang mit einer Fehlgeburt"),
    ("J'ai fait une fausse couche, je paie la franchise ?", "fr", "bag-fr-maternite", "avec la fausse couche"),
    ("I had a miscarriage, do I pay the deductible?", "en", "bag-mutterschaft", "Zusammenhang mit einer Fehlgeburt"),
])
def test_miscarriage_question_gets_the_piece_that_exempts_it(monkeypatch, index, text, lang, page, words):
    """CSS-176 re-test: the answer said the ordinary Franchise applies; the page exempts these services."""
    monkeypatch.setenv("RETRIEVAL", "on")
    monkeypatch.setattr(context, "retrieve", lambda q, lg: (answer._CORE[answer.source_language(lg)] + "#0",))
    ids, pieces = answer.select_context(text, lang)
    assert page in ids
    assert words in answer._system_prompt(tuple(ids), pieces)
