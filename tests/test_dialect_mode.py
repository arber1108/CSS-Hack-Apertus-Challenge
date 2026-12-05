"""CSS-133: experimental Swiss German answer mode. Off by default; when on, every check still runs."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from src import answer as pipeline
from src.answer import respond
from src.guardrails import failed


def router(label: str = "answer"):
    return lambda text, history=None: SimpleNamespace(label=label, abstain=False, confidence=0.9)


def llm(*answers: dict):
    seen: list[str] = []

    def call(messages, schema, fast):
        if fast:
            return {"needs_calculation": False, "bill": None, "deductible": None}
        seen.append(messages[-1]["content"])
        return answers[min(len(seen), len(answers)) - 1]

    call.seen = seen
    return call


STANDARD = {"answer_text": "Die Franchise ist der Betrag, den Sie jedes Jahr zuerst selbst zahlen.",
            "sources": ["bag-kostenbeteiligung"], "assumptions": [], "not_covered": False}
SWISS = {"answer_text": "D Franchise isch de Betrag, wo Si jedes Jahr zersch sälber zahled.",
         "sources": ["bag-kostenbeteiligung"], "assumptions": [], "not_covered": False}
QUESTION = "Was ist die Franchise?"


def test_off_by_default_the_prompt_and_answer_are_unchanged(monkeypatch):
    monkeypatch.setattr(pipeline, "ANSWER_DIALECT", "")
    plain, explicit = llm(STANDARD), llm(STANDARD)
    a = respond(QUESTION, "de", llm=plain, router=router())
    b = respond(QUESTION, "de", llm=explicit, router=router(), dialect_mode=None)
    assert plain.seen == explicit.seen and "gsw" not in plain.seen[0]
    assert a["answer"]["answer_text"] == b["answer"]["answer_text"] == STANDARD["answer_text"]


@pytest.mark.parametrize("how", ["request", "env"])
def test_on_asks_for_swiss_german_and_passes_the_checks(monkeypatch, how):
    monkeypatch.setattr(pipeline, "ANSWER_DIALECT", "gsw" if how == "env" else "")
    fake = llm(SWISS)
    answer = respond(QUESTION, "de", llm=fake, router=router(),
                     dialect_mode="gsw" if how == "request" else None)["answer"]
    assert 'dialect="gsw"' in fake.seen[0] and "Swiss German" in fake.seen[0]
    assert answer["answer_text"] == SWISS["answer_text"] and failed(answer) == []  # C-LANG takes gsw as German


def test_on_still_catches_an_invented_number_and_a_recommendation():
    wrong = {**SWISS, "answer_text": "Si zahled CHF 999 sälber."}
    answer = respond(QUESTION, "de", llm=llm(wrong, wrong), router=router(), dialect_mode="gsw")["answer"]
    assert answer["route"] == "handover" and "999" not in answer["answer_text"]  # C-NUM twice: safe template
    advice = {**SWISS, "answer_text": "Ich würd Ihne d Franchise 2500 empfehle, nämed Si die."}
    answer = respond(QUESTION, "de", llm=llm(advice, advice), router=router(), dialect_mode="gsw")["answer"]
    assert "nämed Si" not in answer["answer_text"]  # C-REC caught it


def test_on_leaves_french_and_italian_alone():
    fake = llm({"answer_text": "La franchise est le montant que vous payez vous-même chaque année.",
                "sources": ["bag-fr-participation-aux-couts"], "assumptions": [], "not_covered": False})
    respond("Qu'est-ce que la franchise ?", "fr", llm=fake, router=router(), dialect_mode="gsw")
    assert "gsw" not in fake.seen[0]


def test_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        respond(QUESTION, "de", llm=llm(STANDARD), router=router(), dialect_mode="bern")
