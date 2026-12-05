"""CSS-180: the answer says `dialect: "gsw"` when its text is Swiss German, so the widget greys out "Anhören".

There is no Swiss German voice (Qwen3-TTS reads Standard German, French, Italian and English, AD12).
Every other answer has `dialect: None` and keeps its voice.
"""

from __future__ import annotations

import pytest

from src import answer as pipeline
from src.answer import respond, with_dialect
from tests.test_dialect_mode import QUESTION, STANDARD, SWISS, llm, router


@pytest.fixture(autouse=True)
def mode_off(monkeypatch):
    monkeypatch.setattr(pipeline, "ANSWER_DIALECT", "")


def test_standard_german_answer_keeps_its_voice():
    answer = respond(QUESTION, "de", llm=llm(STANDARD), router=router())["answer"]
    assert answer["dialect"] is None


def test_mundart_switch_answer_is_marked_swiss_german():
    answer = respond(QUESTION, "de", llm=llm(SWISS), router=router(), dialect_mode="gsw")["answer"]
    assert answer["answer_text"] == SWISS["answer_text"] and answer["dialect"] == "gsw"


def test_caller_who_writes_swiss_german_gets_a_marked_answer():
    # CSS-92: no switch, the caller's own Swiss German turns the dialect on.
    answer = respond("Was isch d Franchise und wie vill muess i zahle?", "de", llm=llm(SWISS), router=router())["answer"]
    assert answer["dialect"] == "gsw"


def test_draft_that_fell_back_to_standard_german_keeps_its_voice():
    # Mundart asked for, but the text is Standard German: reading it aloud is fine.
    answer = respond(QUESTION, "de", llm=llm(STANDARD), router=router(), dialect_mode="gsw")["answer"]
    assert answer["answer_text"] == STANDARD["answer_text"] and answer["dialect"] is None


def test_fixed_reply_in_swiss_german_is_marked():
    # The medical referral is a fixed reply with a Swiss German variant (CSS-89 to CSS-91).
    answer = respond("I ha sit geschter Brustschmerze, was mues i mache?", "de", llm=llm(SWISS), router=router())["answer"]
    assert answer["route"] == "medical_referral" and "chönd Si" in answer["answer_text"]
    assert answer["dialect"] == "gsw"


def test_french_answer_with_the_switch_on_keeps_its_voice():
    fr = {"answer_text": "La franchise est le montant que vous payez vous-même chaque année.",
          "sources": ["bag-fr-participation-aux-couts"], "assumptions": [], "not_covered": False}
    answer = respond("Qu'est-ce que la franchise ?", "fr", llm=llm(fr), router=router(), dialect_mode="gsw")["answer"]
    assert answer["dialect"] is None


def test_mundart_from_apertus_on_its_own_is_marked():
    # The answer prompt mirrors Swiss German; a caller turn with one marker word does not set the dialect flag.
    answer = respond("Und gilt das au für Chind?", "de", llm=llm(SWISS), router=router())["answer"]
    assert answer["answer_text"] == SWISS["answer_text"] and answer["dialect"] == "gsw"


@pytest.mark.parametrize(("text", "expected"), [
    (SWISS["answer_text"], "gsw"),
    (STANDARD["answer_text"], None),
    ("La franchise est le montant que vous payez vous-même chaque année.", None),
    ("The deductible is the amount you pay yourself each year.", None),
    ("", None),
])
def test_with_dialect(text, expected):
    assert with_dialect({"answer_text": text})["dialect"] == expected


def test_with_dialect_leaves_an_empty_answer_alone():
    assert with_dialect({}) == {}
