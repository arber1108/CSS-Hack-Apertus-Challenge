"""Numbers to words before TTS (CSS-70): amounts must be read as the same amounts, per language."""

import json
from pathlib import Path

import pytest

from src.stt.amounts import extract_amounts
from src.tts.normalize import base_language, normalize, split_sentences

ANSWERS = json.loads(Path("data/synthetic_tts/answers.json").read_text())["answers"]


@pytest.mark.parametrize("text, lang, spoken", [
    ("CHF 2'500", "de", "zweitausendfünfhundert Franken"),
    ("Fr. 2500.-", "de", "zweitausendfünfhundert Franken"),
    ("2’500 Franken", "de", "zweitausendfünfhundert Franken"),
    ("CHF 700.–", "de", "siebenhundert Franken"),
    ("CHF 1'000", "de", "tausend Franken"),
    ("CHF 1.000", "de", "tausend Franken"),
    ("CHF 1'234.50", "de", "tausendzweihundertvierunddreissig Franken fünfzig"),
    ("10 %", "de", "zehn Prozent"),
    ("10%", "de", "zehn Prozent"),
    ("CHF 2'500", "fr", "deux mille cinq cents francs"),
    ("10 %", "fr", "dix pour cent"),
    ("CHF 70", "fr", "septante francs"),
    ("CHF 1", "fr", "un franc"),
    ("CHF 2'500", "it", "duemilacinquecento franchi"),
    ("CHF 1'234.50", "it", "milleduecentotrentaquattro franchi e cinquanta"),
    ("10 %", "it", "dieci per cento"),
    ("im Jahr 2026", "de", "im Jahr zweitausendsechsundzwanzig"),
    ("ab dem 1.1.2026", "de", "ab dem ersten Januar zweitausendsechsundzwanzig"),
    ("CHF 300 bis CHF 2'500", "de", "dreihundert Franken bis zweitausendfünfhundert Franken"),
    ("300–2500 Franken", "de", "dreihundert bis zweitausendfünfhundert Franken"),
    ("0844 277 277", "de", "null acht vier vier, zwei sieben sieben, zwei sieben sieben"),
    ("z.B. CHF 300", "de", "zum Beispiel dreihundert Franken"),
    ("auf priminfo.admin.ch.", "de", "auf priminfo Punkt admin Punkt C H."),
    ("sur priminfo.admin.ch", "fr", "sur priminfo point admin point C H"),
])
def test_numbers_as_words(text, lang, spoken):
    assert normalize(text, lang) == spoken


def test_markdown_and_links_are_not_read():
    out = normalize("**Selbstbehalt**: siehe [BAG](https://www.bag.admin.ch/x) oder https://priminfo.admin.ch\n- Punkt", "de")
    assert out == "Selbstbehalt: siehe BAG oder\nPunkt"


def test_franchise_is_respelled_for_the_german_voice():
    assert normalize("Ihre Franchise und die Wahlfranchise", "de") == "Ihre Franschiese und die Wahlfranschiese"
    assert normalize("votre franchise", "fr") == "votre franchise"


def test_dialect_and_unknown_languages_are_read_in_german():
    assert base_language("gsw") == base_language("de-CH-VS") == base_language("es") == base_language(None) == "de"
    assert base_language("en") == "en"  # CSS-77
    assert base_language("fr-CH") == "fr"


@pytest.mark.parametrize("case", ANSWERS, ids=[a["id"] for a in ANSWERS])
def test_no_digits_left_and_amounts_kept(case):
    """Every test answer: no digit is left for the TTS to guess, and the words still mean the same amounts."""
    spoken = normalize(case["text"], case["lang"])
    assert not any(ch.isdigit() for ch in spoken), spoken
    assert set(case["expected_amounts"]) <= set(extract_amounts(spoken)), spoken


def test_sentences_are_split_and_short_ones_joined():
    text = "Ja. Zuerst zahlen Sie die Franchise bis zum vollen Betrag. Danach zahlen Sie zehn Prozent Selbstbehalt."
    assert split_sentences(text) == [
        "Ja. Zuerst zahlen Sie die Franchise bis zum vollen Betrag.",
        "Danach zahlen Sie zehn Prozent Selbstbehalt.",
    ]


def test_long_sentences_are_cut_at_a_comma():
    text = ", ".join(["eine lange Aufzählung von Dingen"] * 20) + "."
    chunks = split_sentences(text, max_chars=120)
    assert all(len(c) <= 120 for c in chunks)
    assert " ".join(chunks) == text


# --- English (CSS-77) ------------------------------------------------------------------------------
def test_english_amounts_with_comma_thousands_are_read_as_words():
    assert normalize("CHF 2,500", "en") == "two thousand five hundred francs"
    assert normalize("CHF 2'500", "en") == "two thousand five hundred francs"
    assert normalize("You pay 10 % co-payment, max. CHF 700.", "en") == (
        "You pay ten percent co-payment, maximum seven hundred francs.")


def test_english_phone_numbers_and_language():
    assert "zero eight four four" in normalize("Call 0844 277 277.", "en")
    assert base_language("en-GB") == "en"


def test_every_language_has_a_model_language():
    """CSS-77: a language the normaliser reads must also be known to the TTS model (else KeyError)."""
    from src.tts.backends import MODEL_LANGUAGE
    from src.tts.normalize import LANGS

    assert set(LANGS) <= set(MODEL_LANGUAGE)
