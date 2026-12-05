"""Hospital stay in the caller's words (CSS-87, src/hospital.py): days by rule, never by the model."""

import re

import pytest

from src.hospital import hospital_days, hospital_exempt
from src.router.medical import is_about_child


@pytest.mark.parametrize(("text", "days"), [
    ("Ich war 5 Tage im Spital", 4),  # the exit day is free
    ("3 Nächte im Spital", 3),
    ("i bi drü täg im spital gsi", 2),
    ("J'ai été hospitalisé 4 jours", 3),
    ("Sono stato in ospedale cinque giorni", 4),
    ("I spent two nights in hospital", 2),
    ("one day in hospital", 0),
])
def test_hospital_days(text, days):
    assert hospital_days(text) == days


@pytest.mark.parametrize("text", ["3 Tage krank, Rechnung 800", "Spitalrechnung 8000, Franchise 300", "Hallo"])
def test_no_hospital_stay(text):
    assert hospital_days(text) is None


@pytest.mark.parametrize(("turns", "reason"), [
    (["Ich bin 22 und studiere"], "ausbildung"),
    (["Ich mache eine Lehre", "war 3 Tage im Spital"], "ausbildung"),
    (["Je suis étudiant"], "ausbildung"),
    (["Ich bin 30 und studiere"], None),
    (["Spital nach der Geburt"], "mutterschaft"),
    (["Rechnung 800, Franchise 300"], None),
])
def test_hospital_exempt(turns, reason):
    assert hospital_exempt(turns) == reason


# A24: a hospital stay with days but no bill gets the rule and CHF 15 per chargeable day, without a model call.
from src.answer import respond  # noqa: E402
from src.guardrails import behaviour_of  # noqa: E402
from src.hospital import no_bill_reply, stay_without_bill  # noqa: E402


def _no_model(*_args, **_kwargs):
    raise AssertionError("the model must not be called")


def test_stay_without_bill_only_when_no_other_number():
    assert stay_without_bill("Ich war 3 Tage im Spital, was zahle ich?") == 2
    assert stay_without_bill("4 Nächte im Spital, was kostet das?") == 4
    assert stay_without_bill("3 Tage im Spital, Rechnung 4000, was zahle ich?") is None
    assert stay_without_bill("3 Tage krank, was zahle ich?") is None
    assert stay_without_bill("1 Tag im Spital, was zahle ich?") is None  # only the exit day: nothing to add


def test_a24_answers_with_the_rule_and_the_contribution():
    record = respond("Ich war 3 Tage im Spital, was zahle ich?", "de", llm=_no_model, router=_no_model)
    answer = record["answer"]
    assert behaviour_of(answer) == "answer"
    assert "CHF 30" in answer["answer_text"] and "CHF 15" in answer["answer_text"]
    assert [c["id"] for c in answer["checks"] if not c["passed"]] == []
    assert {s["id"] for s in answer["sources"]} >= {"law-kvv-art-93-103-104"}


def test_no_bill_reply_in_every_language():
    for lang in ("de", "fr", "it", "en"):
        text, sources, output = no_bill_reply(2, lang)
        assert "30" in text and "15" in text and output["hospital_contribution"] == "30.00" and sources
    assert "Spitalbiitrag" in no_bill_reply(2, "de", dialect=True)[0]


def test_french_caller_with_hint_gets_french():
    answer = respond("J'ai passé 5 jours à l'hôpital, combien je paie ?", "fr", llm=_no_model, router=_no_model)["answer"]
    assert answer["language"].startswith("fr") and "CHF 60" in answer["answer_text"]
    assert [c["id"] for c in answer["checks"] if not c["passed"]] == []


@pytest.mark.parametrize("text", ["I bi 3 Täg im Spital gsi, was mues i zahle?",
                                  "Ich bi 3 Täg im Spital gläge, was muess ich zahle?"])
def test_swiss_german_stay_without_bill_without_hint(text):
    # Mac test on PR 224: Swiss German has no language hit, the dialect flag is the signal.
    answer = respond(text, llm=_no_model, router=_no_model)["answer"]
    assert behaviour_of(answer) == "answer" and "CHF 30" in answer["answer_text"]
    assert "Spitalbiitrag" in answer["answer_text"]
    assert [c["id"] for c in answer["checks"] if not c["passed"]] == []


def test_swiss_german_days_are_not_an_age():
    # "I bi 3 Täg im Spital gsi" was read as "I am 3" (a child).
    assert not is_about_child("I bi 3 Täg im Spital gsi")
    assert not is_about_child("Ich bi 2 Nächt im Spital gsi")
    assert is_about_child("I bi 15 und ha e Rechnig")


def test_child_and_bill_go_the_usual_way():
    for text in ("Mein Kind war 3 Tage im Spital, was zahle ich?", "Ich war 3 Tage im Spital, Rechnung 4000, was zahle ich?"):
        try:
            respond(text, "de", llm=_no_model, router=_no_model)
        except AssertionError:
            continue
        raise AssertionError(f"{text!r} did not reach the router")


@pytest.mark.parametrize("lang, page", [("de", "bag-kostenbeteiligung"), ("fr", "bag-fr-participation-aux-couts"),
                                        ("it", "bag-it-partecipazione-costi"), ("en", "bag-kostenbeteiligung")])
def test_no_bill_reply_cites_the_bag_page_of_the_callers_language(lang, page):
    """CSS-178: the Priminfo FAQ cited before has no hospital contribution; the BAG page states every rule."""
    from src.knowledge_base import load_sources

    _, sources, _ = no_bill_reply(2, lang)
    assert sources[0] == page and "law-kvv-art-93-103-104" in sources  # KVV Art. 104: the exit day
    text = next(s.text for s in load_sources() if s.id == page)
    for number in ("300", "10", "700", "15"):
        assert re.search(rf"\b{number}\b", text), (page, number)
