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
def test_every_template_has_de_fr_it_en(kind):
    assert set(TEMPLATES[kind]) == {"de", "fr", "it", "en"}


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
