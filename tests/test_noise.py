"""Turns without a question (src/noise.py): fixed clarify reply at once, no router or Apertus call."""

import json
from pathlib import Path

import pytest

from src.answer import respond
from src.guardrails import failed
from src.noise import is_noise
from src.safe_templates import TEMPLATES
from src.testset import load_cases


@pytest.mark.parametrize("text", ["test, test test", "Test.", "Hallo?", "äh ähm", "123", "sdfgh", "qwertz", "...",
                                  "Hallo, hallo, Mikrofon Test eins zwei drei", "Salut, test", "Ok", "Ja",
                                  "Tach, tach, tach, tach, tach.", "Tach.", "Guten Tag", "Blubb blubb blubb",
                                  "Hallo? Hallo?"])
def test_noise(text):
    assert is_noise(text)


@pytest.mark.parametrize("text", ["Franchise?", "Was ist ein Selbstbehalt?", "Test: was zahle ich bei 800 Franken?",
                                  "Hallo, ich habe eine Frage zur Rechnung", "Grüezi, wie funktioniert das?", "Franchise? Franchise?",
                                  "Selbstbehalt"])
def test_real_questions_pass(text):
    assert not is_noise(text)


@pytest.mark.parametrize("text", ["Nein.", "800", "Ja", "Ok"])
def test_short_answers_after_a_bot_question_pass(text):
    assert not is_noise(text, follow_up=True)
    assert is_noise("test test", follow_up=True)


def test_no_eval_case_is_noise():
    cases = [c["input"] for c in load_cases()]
    cases += [c["input"] for c in json.loads(Path("data/guardrail_cases.json").read_text(encoding="utf-8"))["cases"]]
    cases += [json.loads(line)["text"] for line in Path("data/router/examples.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [t for t in cases if is_noise(t)] == []


def test_noise_gets_the_unclear_reply_without_any_model_call():
    def boom(*args, **kwargs):  # pragma: no cover - must not be called
        raise AssertionError("no model call for noise")

    answer = respond("test, test test", "de", llm=boom, router=boom)["answer"]
    assert answer["route"] == "clarify" and answer["clarify_kind"] == "unclear"
    assert answer["answer_text"] == TEMPLATES["clarify_unclear"]["de"]
    assert failed(answer) == [], failed(answer)


def test_repeated_word_is_noise_after_a_bot_turn_too_but_not_a_repeated_answer():
    assert is_noise("Tach, tach, tach, tach, tach.", follow_up=True)
    assert not is_noise("Nein, nein.", follow_up=True)
    assert not is_noise("800 800", follow_up=True)


def test_tach_voice_message_gets_the_unclear_reply_without_any_model_call():
    """Widget voice message (5 Dec) that got a generated explanation of Franchise and Selbstbehalt."""
    def boom(*args, **kwargs):  # pragma: no cover - must not be called
        raise AssertionError("no model call for noise")

    answer = respond("Tach, tach, tach, tach, tach.", "de-CH", llm=boom, router=boom)["answer"]
    assert answer["clarify_kind"] == "unclear" and answer["answer_text"] == TEMPLATES["clarify_unclear"]["de"]
