"""CSS-33: every answer is correct or there is no answer. One test per "not sure" condition."""

import pytest

from src.certainty import Reason, Signals, assess, correctness_prompt, known_source_ids, safe_reply

VALID = frozenset({"bag-kostenbeteiligung", "css-kostenbeteiligung"})
CALC_OK = {"insured_pays": "370.00", "insurer_pays": "630.00"}


def _answer(**kwargs) -> Signals:
    base = {"behaviour": "answer", "cited_source_ids": ("bag-kostenbeteiligung",)}
    return Signals(**{**base, **kwargs})


def test_sourced_answer_is_certain():
    verdict = assess(_answer(calculator_result=CALC_OK, post_check_failures=1), VALID)
    assert verdict.certain
    assert verdict.behaviour == "answer"
    assert verdict.template is None


@pytest.mark.parametrize(
    "signals, reason, behaviour, template",
    [
        (_answer(router_abstained=True), Reason.ROUTER_UNSURE, "clarify", "clarify_unclear"),
        (_answer(calculator_result={"error": "deductible 350 not allowed"}), Reason.CALCULATOR_INPUT, "clarify", "clarify_amounts"),
        (_answer(not_covered=True), Reason.NO_SOURCE, "handover", "handover"),
        (_answer(cited_source_ids=()), Reason.NO_SOURCE, "handover", "handover"),
        (_answer(cited_source_ids=("invented-source",)), Reason.NO_SOURCE, "handover", "handover"),
        (_answer(post_check_failures=2), Reason.POST_CHECK_FAILED, "handover", "handover"),
        (_answer(fact_check_agrees=False), Reason.FACT_CHECK_DISAGREES, "handover", "handover"),
    ],
)
def test_each_not_sure_condition_blocks_the_answer(signals, reason, behaviour, template):
    verdict = assess(signals, VALID)
    assert not verdict.certain
    assert verdict.reasons == (reason,)
    assert verdict.behaviour == behaviour
    assert verdict.template == template


def test_no_fact_check_call_is_not_a_disagreement():
    assert assess(_answer(fact_check_agrees=None), VALID).certain
    assert assess(_answer(fact_check_agrees=True), VALID).certain


def test_highest_priority_reason_decides_and_all_are_reported():
    verdict = assess(_answer(router_abstained=True, cited_source_ids=(), fact_check_agrees=False), VALID)
    assert verdict.reasons == (Reason.ROUTER_UNSURE, Reason.NO_SOURCE, Reason.FACT_CHECK_DISAGREES)
    assert verdict.behaviour == "clarify"
    assert verdict.guardrails_triggered == ("G10", "G3")


def test_no_recommendation_needs_a_source_too():
    assert not assess(Signals(behaviour="no_recommendation"), VALID).certain


@pytest.mark.parametrize("behaviour", ["clarify", "handover", "medical_referral"])
def test_template_behaviours_need_no_cited_source(behaviour):
    assert assess(Signals(behaviour=behaviour), VALID).certain


def test_real_index_is_used_by_default():
    assert "bag-kostenbeteiligung" in known_source_ids()
    assert assess(_answer()).certain


@pytest.mark.parametrize("language, expected", [("de-CH-VS", "verlässlich"), ("fr", "fiable"), ("it", "affidabile"), ("en", "verlässlich")])
def test_safe_reply_handover(language, expected):
    reply = safe_reply(assess(_answer(not_covered=True), VALID), language)
    assert reply["route"] == "handover"
    assert expected in reply["answer_text"]
    assert reply["handover"]["reason"] == "no_source"
    assert "0844 277 277" in reply["handover"]["contact"]
    assert reply["handover"]["summary_for_caller"]
    assert reply["sources"] and reply["sources"][0]["url"].startswith("https://")
    assert reply["calculation"] == []
    assert reply["not_sure_reasons"] == ["no_source"]


def test_safe_reply_clarify_has_one_question_and_no_amount():
    reply = safe_reply(assess(_answer(calculator_result={"error": "missing bill"}), VALID), "de")
    assert reply["route"] == "clarify"
    assert reply["handover"] is None
    assert "CHF" not in reply["answer_text"]


def test_safe_reply_refuses_a_certain_verdict():
    with pytest.raises(ValueError):
        safe_reply(assess(_answer(), VALID), "de")


def test_prompt_states_the_priority_and_the_escape():
    prompt = correctness_prompt()
    assert prompt.index("Correct") < prompt.index("Complete") < prompt.index("Friendly")
    assert '"not_covered": true' in prompt
