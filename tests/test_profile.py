"""Context bar of the widget (CSS-71): Franchise and amount already paid as a parameter."""

from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.answer import calculator_inputs, respond
from src.profile import Profile, from_request
from src.router.inputs import check_inputs


def test_paid_counts_to_the_franchise_first_then_to_the_selbstbehalt():
    p = Profile(deductible=500, paid=Decimal(620))
    assert (p.deductible_used, p.copay_used) == (500, 120)
    assert Profile(deductible=2500, paid=Decimal(500)).copay_used == 0


@pytest.mark.parametrize("kwargs", [
    {"deductible": 350},  # no such Franchise
    {"deductible": 0},  # 0 only for children
    {"deductible": 300, "paid": Decimal(1001)},  # more than Franchise + cap 700
    {"paid": Decimal(100)},  # paid without a Franchise
    {"deductible": 600, "is_child": True, "paid": Decimal(951)},  # child cap 350
])
def test_invalid_settings_are_refused(kwargs):
    with pytest.raises(ValueError):
        Profile(**kwargs)


def test_empty_settings_are_no_profile():
    assert from_request(None) is None and from_request({}) is None
    assert from_request({"deductible": None, "paid": 0}) is None
    assert from_request({"deductible": 0, "is_child": True}).deductible == 0


def test_sentence_reads_like_the_caller_and_passes_the_router_rules():
    p = Profile(deductible=300, paid=Decimal(450))
    assert p.sentence() == ("Meine Franchise ist 300 Franken, davon schon 300 Franken bezahlt "
                            "und schon 150 Franken Selbstbehalt bezahlt.")
    # G10-R4 (Franchise missing) no longer fires, R2 (contradiction) does not misread the Selbstbehalt.
    assert check_inputs("Ich habe eine Rechnung von 800 Franken. Was zahle ich?") is not None
    assert check_inputs("Ich habe eine Rechnung von 800 Franken. Was zahle ich?\n" + p.sentence()) is None
    child = Profile(deductible=0, paid=Decimal(200), is_child=True)
    assert check_inputs("Rechnung 500 Franken, was zahle ich?\n" + child.sentence()) is None


def _calc(result):
    seen = []

    def fake(messages, schema, fast):
        seen.append(messages[-1]["content"])
        return result

    fake.seen = seen
    return fake


def test_calculator_takes_franchise_and_paid_from_the_bar():
    fake = _calc({"needs_calculation": True, "bill": 800, "deductible": None})
    args = calculator_inputs("Ich habe eine Rechnung von 800 Franken. Was zahle ich?", fake,
                             profile=Profile(deductible=2500, paid=Decimal(500)))
    assert args == {"bill": 800, "deductible": 2500, "deductible_used": 500}
    assert "<settings>" in fake.seen[0]


def test_what_the_caller_says_now_wins_over_the_bar():
    fake = _calc({"needs_calculation": True, "bill": 1000, "deductible": 2500, "deductible_used": 500})
    args = calculator_inputs("Franchise 300, Rechnung 1000 Franken. Was zahle ich?", fake,
                             profile=Profile(deductible=2500, paid=Decimal(500)))
    assert args == {"bill": 1000, "deductible": 300}


def test_the_bar_wins_over_older_turns():
    history = [{"role": "user", "content": "Meine Franchise ist 300 Franken."},
               {"role": "assistant", "content": "Danke."}]
    fake = _calc({"needs_calculation": True, "bill": 1000, "deductible": 300})
    args = calculator_inputs("Rechnung 1000 Franken, was zahle ich?", fake, history, Profile(deductible=1000))
    assert args == {"bill": 1000, "deductible": 1000}


def test_child_from_the_bar():
    fake = _calc({"needs_calculation": True, "bill": 400, "deductible": None})
    args = calculator_inputs("Rechnung 400 Franken, was zahle ich?", fake,
                             profile=Profile(deductible=0, is_child=True))
    assert args == {"bill": 400, "deductible": 0, "is_child": True}


def test_respond_calculates_with_the_bar_instead_of_asking():
    calls = []

    def router(text, history=None):
        calls.append(text)
        return SimpleNamespace(label="answer", abstain=False, confidence=0.9)

    answers = []

    def llm(messages, schema, fast):
        if fast:
            return {"needs_calculation": True, "bill": 1000, "deductible": None}
        answers.append(messages[-1]["content"])
        return {"answer_text": "Sie zahlen CHF 370, die Versicherung CHF 630.", "sources": ["bag-kostenbeteiligung"],
                "assumptions": [], "uncertainty": None, "not_covered": False}

    record = respond("Ich habe eine Rechnung von 1000 Franken. Was zahle ich?", "de",
                     profile=Profile(deductible=300), llm=llm, router=router)
    assert "Meine Franchise ist 300 Franken." in calls[0]
    assert record["calculator_output"]["insured_pays"] == "370.00"
    assert "Settings picked in the app" in answers[0]


def test_api_accepts_and_checks_the_profile(monkeypatch):
    from src import answer as pipeline
    from src.api.main import app

    seen = {}

    def fake(text, lang=None, history=None, profile=None, **kw):
        seen["profile"] = profile
        return {"answer": {"route": "explain", "answer_text": "ok", "sources": [], "checks": []}}

    monkeypatch.setattr(pipeline, "respond", fake)
    c = TestClient(app)
    r = c.post("/api/answer", json={"text": "Was zahle ich?", "profile": {"deductible": 2500, "paid": 500}})
    assert r.status_code == 200 and seen["profile"] == Profile(deductible=2500, paid=Decimal(500))
    assert c.post("/api/answer", json={"text": "x", "profile": {"deductible": 350}}).status_code == 422
    c.post("/api/answer", json={"text": "x"})
    assert seen["profile"] is None
