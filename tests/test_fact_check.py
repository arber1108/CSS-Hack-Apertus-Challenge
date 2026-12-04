"""Fact-check call (src/fact_check.py, CSS-35) with a fake Apertus: what is checked, how the gate acts."""

from src.fact_check import fact_check, fact_check_messages, gate, needs_check, summarise, to_markdown
from src.sources import cite

T2 = "Meine Franchise ist dreihundert Franken und die Rechnung eintausend Franken. Wie viel zahle ich?"
CALC = {"insured_pays": "370.00", "insurer_pays": "630.00"}


def answer(route="calculate", text="Sie zahlen CHF 370, die Versicherung CHF 630.", reasons=()):
    return {"route": route, "language": "de", "answer_text": text, "calculation": [], "assumptions": [],
            "sources": cite(["bag-kostenbeteiligung"]), "uncertainty": None, "handover": None,
            "guardrails_triggered": [], "not_sure_reasons": list(reasons)}


def judge(reply):
    calls = []

    def call(messages, schema, fast):
        calls.append((messages, fast))
        return reply

    call.calls = calls
    return call


def test_only_generated_answers_are_checked():
    assert needs_check(answer("explain"))
    assert needs_check(answer("recommendation_redirect"))
    assert not needs_check(answer("handover"))
    assert not needs_check(answer("clarify"))
    assert not needs_check(answer("calculate", reasons=["no_source"]))


def test_prompt_holds_cited_source_calculator_caller_and_answer():
    messages = fact_check_messages(answer(), T2, CALC)
    user = messages[-1]["content"]
    assert '<source id="bag-kostenbeteiligung"' in user
    assert '"insured_pays": "370.00"' in user
    assert T2 in user
    assert "Sie zahlen CHF 370" in user
    assert "unsupported" in messages[0]["content"]


def test_supported_answer_stays():
    fake = judge({"supported": True, "unsupported_claims": []})
    record = gate({"answer": answer(), "calculator_output": CALC}, T2, "de", fake)
    assert record["answer"]["route"] == "calculate"
    assert record["fact_check"]["checked"] and record["fact_check"]["agrees"]
    assert fake.calls[0][1] is False  # 70B by default


def test_disagreement_replaces_answer_with_handover_template():
    fake = judge({"supported": False, "unsupported_claims": ["'Max. 1000 CHF' – Quelle nennt 700"]})
    record = gate({"answer": answer(), "calculator_output": CALC}, T2, "de", fake, fast=True)
    assert record["answer"]["route"] == "handover"
    assert record["answer"]["not_sure_reasons"] == ["fact_check_disagrees"]
    assert "G3" in record["answer"]["guardrails_triggered"]
    assert record["fact_check"]["draft_answer_text"].startswith("Sie zahlen")
    assert record["fact_check"]["model"] == "8b"


def test_invalid_verdict_counts_as_disagreement():
    verdict = fact_check(answer(), T2, CALC, judge({}))
    assert not verdict["agrees"]
    assert verdict["unsupported_claims"]


def test_fixed_reply_is_not_sent_to_the_judge():
    fake = judge({"supported": True, "unsupported_claims": []})
    record = gate({"answer": answer("handover")}, "Ich will mit einem Menschen reden", "de", fake)
    assert record["fact_check"] == {"checked": False}
    assert not fake.calls


def test_summary_counts_flagged_cases_and_latency():
    records = {
        "T1": {"fact_check": {"checked": True, "agrees": True, "unsupported_claims": [], "seconds": 2.0, "model": "70b"}},
        "T2": {"fact_check": {"checked": True, "agrees": False, "unsupported_claims": ["x"], "seconds": 4.0,
                              "model": "70b"}},
        "T3": {"fact_check": {"checked": False}},
        "T4": None,
    }
    summary = summarise(records)
    assert (summary["checked"], summary["flagged"], summary["latency_s"]["mean"]) == (2, 1, 3.0)
    assert "T2: x" in to_markdown(summary)
