"""Swiss German detector (CSS-88): synthetic text set, router examples, the 10 CSS transcripts."""

import json
from pathlib import Path

import pytest

from src.dialect import hint_is_swiss_german, is_swiss_german, markers

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "data" / "synthetic_text" / "testset.json").read_text(encoding="utf-8"))["cases"]
ROUTER = [json.loads(line) for line in (ROOT / "data" / "router" / "examples.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
CSS_FILES = sorted((ROOT / "data").glob("[01][0-9]_*.txt"))


def _texts(lang: str) -> list[str]:
    return [c["input"] for c in CASES if c["language"] == lang]


def test_synthetic_gsw_cases_are_swiss_german():
    gsw = _texts("gsw")
    hits = [t for t in gsw if is_swiss_german(t)]
    assert len(gsw) >= 10
    assert len(hits) / len(gsw) >= 0.95, [t for t in gsw if t not in hits]


@pytest.mark.parametrize("lang", ["de", "fr", "it", "en"])
def test_synthetic_other_languages_never_swiss_german(lang):
    assert [t for t in _texts(lang) if is_swiss_german(t)] == []


def test_router_examples_no_false_positive():
    other = [r["text"] for r in ROUTER if r["lang"] != "gsw"]
    assert [t for t in other if is_swiss_german(t)] == []
    # CSS-156: two-word smalltalk ("Hoi zäme") carries fewer than two markers; src/smalltalk.py has its own cues.
    gsw = [r["text"] for r in ROUTER if r["lang"] == "gsw" and "smalltalk" not in r["group"]]
    assert sum(map(is_swiss_german, gsw)) / len(gsw) >= 0.9


def test_css_transcripts():
    # The model transcripts are standard German (French for 3 and 4): text alone is not Swiss German.
    # With the region hint the German ones count, the French ones never do.
    assert len(CSS_FILES) == 10
    for f in CSS_FILES:
        text = f.read_text(encoding="utf-8")
        french = "french" in f.name
        assert not is_swiss_german(text), f.name
        assert is_swiss_german(text, hint="de-CH-BS") is (not french), f.name


@pytest.mark.parametrize("hint,expected", [
    ("gsw", True), ("gsw-CH", True), ("de-CH-VS", True), ("de-CH-BE", True),
    ("de", False), ("de-CH", False), ("de-CH-", False), ("fr", False), (None, False), ("", False),
])
def test_hint(hint, expected):
    assert hint_is_swiss_german(hint) is expected


def test_examples():
    assert is_swiss_german("Wie vill muess i zahle?")
    assert is_swiss_german("Mini Franchise isch 300.")
    assert not is_swiss_german("Wie viel muss ich zahlen?")
    assert not is_swiss_german("Mini")  # one marker is not enough
    assert not is_swiss_german("")


def test_abbreviations_links_and_hyphens_do_not_count():
    assert markers("Siehe z.B. Dr. Muster, d.h. per E-Mail, https://www.bag.admin.ch/de/e") == set()


def test_french_italian_with_hint_stay_false():
    assert not is_swiss_german("Je voudrais savoir combien je paie pour la franchise.", hint="gsw")
    assert not is_swiss_german("Quanto pago io per la franchigia e l'aliquota?", hint="de-CH-TI")
