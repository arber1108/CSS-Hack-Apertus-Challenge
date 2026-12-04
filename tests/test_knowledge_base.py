"""Guards for the knowledge base (CSS-15): sources are complete and the bot cannot quote a recommendation."""

from __future__ import annotations

import json
import re

import pytest

from src.knowledge_base import KNOWLEDGE_DIR, build_context, load_sources

SOURCES = {s.id: s for s in load_sources()}

# Phrases from CSS pages that recommend a deductible (test case 7, rule 2: no recommendations).
FORBIDDEN = [
    "Franchise richtig wählen",
    "Choisir la bonne franchise",
    "Scegliere la franchigia giusta",
    "Wir empfehlen Ihnen eine",
    "nous vous recommandons une franchise",
    r"unter CHF 2['’]?000",
    r"unter 2['’]?000 Franken",
]


def test_every_file_has_url_date_and_index_entry() -> None:
    index = {e["id"]: e for e in json.loads((KNOWLEDGE_DIR / "index.json").read_text(encoding="utf-8"))}
    for path in KNOWLEDGE_DIR.glob("*.md"):
        if path.stem in {"challenge-sample-bills", "challenge-upload-amounts"}:  # synthetic samples
            continue
        source = SOURCES[path.stem]
        assert source.url.startswith("https://"), path.name
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", source.retrieved_at), path.name
        assert source.id in index, f"{path.name} missing in index.json"


@pytest.mark.parametrize("phrase", FORBIDDEN)
def test_no_deductible_recommendation_in_context(phrase: str) -> None:
    """The text that goes into the prompt must not contain a CSS deductible recommendation."""
    body = "\n".join(s.text for s in SOURCES.values())
    assert not re.search(phrase, body, flags=re.IGNORECASE), phrase
    # The front-matter notes may name the removed passage, but they never reach the prompt.
    assert not re.search(phrase, build_context(list(SOURCES.values())), flags=re.IGNORECASE)


@pytest.mark.parametrize(
    ("lang", "source_id", "needle"),
    [
        ("de", "priminfo-faq-kostenbeteiligung", "Behandlungsdatum massgebend"),
        ("fr", "priminfo-fr-faq-participation-couts", "La date du traitement est déterminante"),
        ("it", "priminfo-it-faq-partecipazione-costi", "determinante la data della cura"),
    ],
)
def test_case_6_treatment_date_in_plain_language(lang: str, source_id: str, needle: str) -> None:
    assert SOURCES[source_id].lang == lang
    assert needle in SOURCES[source_id].text
    assert SOURCES[source_id].url.startswith("https://www.priminfo.admin.ch/")


@pytest.mark.parametrize(
    "source_id",
    ["priminfo-franchise-faktoren", "priminfo-fr-franchise-facteurs", "priminfo-it-franchigia-fattori"],
)
def test_case_7_neutral_factors_and_calculator(source_id: str) -> None:
    text = SOURCES[source_id].text
    assert "franchisenrechner" in text


@pytest.mark.parametrize("source_id", ["css-kontakt-medizinischer-rat", "css-fr-contact", "css-it-contatto"])
def test_case_10_contact_numbers_match_official_pages(source_id: str) -> None:
    """Numbers checked against the official css.ch pages (DE/FR/IT) on 2026-12-04."""
    text = SOURCES[source_id].text
    for number in ("0844 277 277", "058 277 77 77", "0800 444 333"):
        assert number in text, f"{number} missing in {source_id}"
