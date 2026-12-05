"""CSS-123 / CSS-127: the smoke questions that need no model, and the expectation checks of scripts/smoke_test.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("smoke_test", Path(__file__).parents[1] / "scripts" / "smoke_test.py")
smoke = importlib.util.module_from_spec(spec)
sys.modules["smoke_test"] = smoke
spec.loader.exec_module(smoke)
evaluate, load_cases, run = smoke.evaluate, smoke.load_cases, smoke.run

OFFLINE = load_cases(offline_only=True)


def test_questions_file_loads_with_unique_ids_and_packages():
    cases = load_cases()
    assert len(cases) >= len(OFFLINE) > 0
    assert all(c.get("package", "").startswith("CSS-") for c in cases)


@pytest.mark.parametrize("case", OFFLINE, ids=[c["id"] for c in OFFLINE])
def test_fixed_reply_cases_pass_without_the_model(case):
    row = run([case], url=None, offline=True)[0]
    assert row["passed"], row["fails"]
    assert not row["failed_checks"], row["failed_checks"]


def _answer(text: str, **extra) -> dict:
    return {"route": "answer", "language": "de", "answer_text": text,
            "sources": [{"id": "bag-faq-praemien-kosten"}], "calculation": [], **extra}


def test_amounts_match_in_swiss_and_plain_forms():
    case = {"expect": {"numbers": [2750, 370]}}
    assert evaluate(case, _answer("Sie zahlen CHF 2'750 und dann 370.00.")) == []
    assert evaluate(case, _answer("Sie zahlen CHF 2750.")) == ["amount 370 missing"]


def test_phone_numbers_are_not_amounts():
    case = {"expect": {"no_numbers": True}}
    assert evaluate(case, _answer("Rufen Sie 144 oder +41 58 277 77 77 an, oder 0844 277 277.")) == []
    assert evaluate(case, _answer("Die Prämie ist 412 im Monat."))


def test_unknown_source_and_long_answer_fail():
    fails = evaluate({"expect": {}}, _answer("wort " * 130, sources=[{"id": "nope"}]))
    assert any("words" in f for f in fails) and any("unknown source" in f for f in fails)


def test_route_answer_means_explain_or_calculate():
    case = {"expect": {"route": "answer"}}
    assert evaluate(case, _answer("Die Franchise ist ...", route="explain")) == []
    assert evaluate(case, _answer("Sie zahlen ...", route="calculate")) == []
    assert evaluate(case, _answer("Wie hoch ...", route="clarify"))
