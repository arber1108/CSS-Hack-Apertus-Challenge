"""The fixed "no answer" texts must themselves be correct: no amounts, contacts backed by a source."""

import re

import pytest

from src.knowledge_base import load_sources
from src.safe_templates import CONTACT_SOURCES, HANDOVER_SUMMARY, TEMPLATES, base_language, source_language, template

PHONE = re.compile(r"\+?\d[\d ]{8,}\d")
TEXTS = [(kind, lang, text) for kind, by_lang in TEMPLATES.items() for lang, text in by_lang.items()]


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


@pytest.mark.parametrize("kind", TEMPLATES)
def test_every_template_has_de_gsw_fr_it_en(kind):
    assert set(TEMPLATES[kind]) == {"de", "gsw", "fr", "it", "en"}


@pytest.mark.parametrize("kind", TEMPLATES)
def test_english_has_the_same_phone_numbers_as_german(kind):
    """CSS-77: the English text names exactly the contacts of the German one."""
    assert sorted(map(_digits, PHONE.findall(TEMPLATES[kind]["en"]))) == sorted(
        map(_digits, PHONE.findall(TEMPLATES[kind]["de"])))


@pytest.mark.parametrize("kind, lang, text", TEXTS)
def test_every_phone_number_is_in_a_contact_source(kind, lang, text):
    contact_text = _digits(" ".join(s.text for s in load_sources() if s.id in CONTACT_SOURCES))
    for number in PHONE.findall(text):
        assert _digits(number) in contact_text, f"{kind}/{lang}: {number} has no source"


@pytest.mark.parametrize("kind, lang, text", TEXTS + [("summary", k, v) for k, v in HANDOVER_SUMMARY.items()])
def test_no_amounts_or_percentages(kind, lang, text):
    assert not re.search(r"CHF|Fr\.|%|\d+\s?(Franken|francs|franchi)", text), f"{kind}/{lang}"


@pytest.mark.parametrize("kind, lang, text", TEXTS)
def test_templates_stay_short(kind, lang, text):
    assert len(re.findall(r"[.?!](\s|$)", text)) <= 6
    assert len(text.split()) <= 120


def test_language_fallback():
    assert base_language("de-CH-VS") == "de"
    assert base_language("en") == "en"  # CSS-77: English is answered in English
    assert base_language("en-GB") == "en"
    assert base_language("es") == "de"
    assert base_language(None) == "de"
    assert template("handover", "it-CH").startswith("Purtroppo")


def test_english_cites_the_german_sources():
    assert source_language("en") == "de"
    assert source_language("fr-CH") == "fr"


# --- Swiss German (CSS-89) ---------------------------------------------------------------------
NUMBER = re.compile(r"\d+")


@pytest.mark.parametrize("kind", TEMPLATES)
def test_swiss_german_has_the_same_numbers_as_german(kind):
    """Same phone numbers, opening hours and no extra number: only the wording changes."""
    assert sorted(NUMBER.findall(TEMPLATES[kind]["gsw"])) == sorted(NUMBER.findall(TEMPLATES[kind]["de"]))


@pytest.mark.parametrize("kind", TEMPLATES)
def test_swiss_german_is_swiss_german_and_passes_the_post_checks(kind):
    from src.dialect import is_swiss_german
    from src.guardrails import check_answer, detect_language

    text = TEMPLATES[kind]["gsw"]
    assert is_swiss_german(text)
    assert detect_language(text) in ("de", None)  # C-LANG treats Swiss German as German
    answer = {"route": "clarify", "language": "gsw", "answer_text": text, "calculation": [], "sources": []}
    checks = {c["id"]: c for c in check_answer(answer, None, None, "", "de")["checks"]}
    assert checks["C-REC"]["passed"] and checks["C-NUM"]["passed"] and checks["C-LANG"]["passed"], checks


def test_dialect_flag():
    assert template("handover", "de", dialect=True) == TEMPLATES["handover"]["gsw"]
    assert template("handover", "de-CH-VS", dialect=True) == TEMPLATES["handover"]["gsw"]
    assert template("handover", "de") == TEMPLATES["handover"]["de"]
    assert template("handover", "fr", dialect=True) == TEMPLATES["handover"]["fr"]
    assert template("handover", "en", dialect=True) == TEMPLATES["handover"]["en"]
    assert base_language("gsw") == "de"  # unchanged: gsw is never a key for sources


# --- CSS-108: impossible numbers ----------------------------------------------------------------
from src.knowledge_base import load_sources as _load  # noqa: E402
from src.safe_templates import IMPOSSIBLE, IMPOSSIBLE_SOURCES, impossible_reply, impossible_sources, swiss_amount  # noqa: E402

IMPOSSIBLE_TEXTS = [(kind, lang, text) for kind, by_lang in IMPOSSIBLE.items() for lang, text in by_lang.items()]


@pytest.mark.parametrize("kind", IMPOSSIBLE)
def test_impossible_has_de_fr_it_en_and_sources(kind):
    assert set(IMPOSSIBLE[kind]) == {"de", "gsw", "fr", "it", "en"}
    assert set(IMPOSSIBLE_SOURCES[kind]) == {"de", "fr", "it"}


@pytest.mark.parametrize("kind, lang, text", IMPOSSIBLE_TEXTS)
def test_impossible_rules_are_in_the_cited_sources(kind, lang, text):
    """Every fixed amount (not the caller's {x}/{limit}) is in a cited source; it ends with a question."""
    cited = " ".join(s.text for s in _load() if s.id in impossible_sources(kind, "de" if lang == "gsw" else lang))
    cited = re.sub(r"(?<=\d)[ '’](?=\d{3})", "", cited)
    rules = re.sub(r"(?:art\.|Art\.) [\d ]+(?:(?:und|et|e|and) \d+)?", "", text.replace("{x}", "").replace("{limit}", ""))
    for amount in re.findall(r"\d[\d']*", rules):
        if amount == "0":  # children: "keine Franchise" in the sources
            continue
        assert re.search(rf"\b{amount.replace(chr(39), '')}\b", cited), f"{kind}/{lang}: {amount}"
    assert text.rstrip().endswith("?") and "{x}" in text
    assert len(text.split()) <= 70


def test_impossible_reply_formats_the_callers_numbers():
    assert "CHF 350 " in impossible_reply("invalid_franchise", "de", 350)
    assert "CHF 1'250 " in impossible_reply("copay_over_cap", "en-GB", "1250")
    text = impossible_reply("share_over_bill", "fr", 300, 200)
    assert "CHF 200" in text and "CHF 300" in text
    assert swiss_amount(-200) == "200" and swiss_amount("12.5") == "12.50"
    assert impossible_sources("copay_over_cap", "en") == impossible_sources("copay_over_cap", "de")
    assert "gits" in impossible_reply("invalid_franchise", "de", 350, dialect=True)
    assert "gibt es" in impossible_reply("invalid_franchise", "fr", 350, dialect=True) or "n'existe" in \
        impossible_reply("invalid_franchise", "fr", 350, dialect=True)
