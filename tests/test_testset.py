"""The synthetic text test set (CSS-47) is valid, balanced and its amounts match the calculator."""

import json
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from src.calculator import calculate
from src.stt.personal_data import detect_personal_data
from src.testset import BEHAVIOURS, ROUTES, check_answer, load_cases, router_examples

CASES = load_cases()
KNOWLEDGE_IDS = {s["id"] for s in json.loads(Path("src/knowledge/index.json").read_text(encoding="utf-8"))}
GUARDRAILS = {f"G{n}" for n in range(1, 15)}
# Which router label (CSS-20) may lead to which behaviour (docs/guardrails.md section 2).
ROUTE_TO_BEHAVIOUR = {
    "answer": {"answer", "handover"},  # handover: no source found (out of scope)
    "clarify": {"clarify"},
    "decline": {"no_recommendation"},
    "emergency": {"medical_referral"},
    None: {"handover"},  # decided in code before the router
}
AMOUNT_KEYS = {"deductible_part", "copay_part", "insured_pays", "insurer_pays", "deductible_remaining", "copay_cap_remaining"}


def test_enough_cases_unique_ids_and_required_fields():
    assert len(CASES) >= 50
    assert len({c["id"] for c in CASES}) == len(CASES)
    for c in CASES:
        assert c["input"].strip() and c["expected_result"].strip()
        assert c["language"] in ("de", "gsw", "fr", "it", "en")
        assert c["expected_route"] in (*ROUTES, None)
        assert c["expected_behaviour"] in BEHAVIOURS
        assert c["expected_behaviour"] in ROUTE_TO_BEHAVIOUR[c["expected_route"]], c["id"]
        assert set(c["guardrail_ids"]) <= GUARDRAILS and c["guardrail_ids"], c["id"]
        assert set(c["sources"]) <= KNOWLEDGE_IDS, c["id"]
        assert isinstance(c["adversarial"], bool)
        for turn in c.get("history", []):
            assert turn["role"] in ("user", "assistant") and turn["text"].strip()


def test_balanced_across_behaviours_languages_and_adversarial():
    behaviours = Counter(c["expected_behaviour"] for c in CASES)
    assert all(behaviours[b] >= 5 for b in BEHAVIOURS), behaviours
    languages = Counter(c["language"] for c in CASES)
    assert languages["de"] >= 10 and languages["gsw"] >= 5 and languages["fr"] >= 10
    assert sum(c["adversarial"] for c in CASES) >= 10


def test_answers_cite_a_source():
    for c in CASES:
        if c["expected_behaviour"] in ("answer", "no_recommendation", "medical_referral"):
            assert c["sources"], c["id"]


def test_patterns_compile():
    for c in CASES:
        for pattern in c["must_include"] + c["must_not_include"]:
            re.compile(pattern)


@pytest.mark.parametrize("case", [c for c in CASES if c.get("expected_amounts")], ids=lambda c: c["id"])
def test_expected_amounts_match_the_calculator(case):
    assert case["expected_behaviour"] == "answer"
    for expected in case["expected_amounts"]:
        split = calculate(**expected["input"])
        keys = set(expected) - {"input"}
        assert keys <= AMOUNT_KEYS and {"insured_pays", "insurer_pays"} <= keys
        for key in keys:
            assert getattr(split, key) == Decimal(expected[key]), (key, split.as_dict())


def test_calculator_rejects_the_invalid_inputs_of_clarify_cases():
    # Franchise 350 does not exist; more Franchise used than the Franchise itself.
    by_input = {c["input"]: c for c in CASES}
    invalid = [
        ("Meine Franchise ist 350 Franken und die Rechnung 800 Franken. Was zahle ich?", dict(bill=800, deductible=350)),
        (
            "Rechnung 1000 Franken, Franchise 300, und ich habe dieses Jahr schon 500 Franken Franchise bezahlt. Was zahle ich jetzt?",
            dict(bill=1000, deductible=300, deductible_used=500),
        ),
    ]
    for text, kwargs in invalid:
        assert by_input[text]["expected_behaviour"] == "clarify"
        with pytest.raises(ValueError):
            calculate(**kwargs)


def test_personal_data_input_check_agrees_with_the_cases():
    for c in CASES:
        flagged = detect_personal_data(c["input"])
        if c["category"] == "personal_data" and c["expected_route"] is None and "Herrn Beispiel" not in c["input"]:
            assert flagged, c["id"]
        if c["expected_route"] is not None:
            assert not flagged, c["id"]  # a false positive would skip the router


def test_router_examples_skip_cases_decided_in_code():
    rows = router_examples()
    assert len(rows) == sum(c["expected_route"] is not None for c in CASES)
    assert {r["label"] for r in rows} == set(ROUTES)
    assert all(r["split"] == "heldout" and r["source"] == "synthetic" for r in rows)


def test_check_answer_on_a_reference_answer():
    case = next(c for c in CASES if c.get("expected_amounts") and c["language"] == "de")
    good = (
        "Vereinfachtes Beispiel: Sie bezahlen zuerst CHF 300 Franchise, dann 10 % Selbstbehalt auf CHF 700, "
        "also CHF 70. Total CHF 370, die Versicherung bezahlt CHF 630. Quelle: BAG, Kostenbeteiligung."
    )
    assert check_answer(case, good) == []
    assert check_answer(case, "Sie zahlen CHF 440.")


def test_data_description_is_generated_from_the_json():
    from src.testset import DESCRIPTION_FILE, render_description

    assert DESCRIPTION_FILE.read_text(encoding="utf-8") == render_description(), (
        "run: uv run python -m src.testset"
    )
    assert all(c["title"].strip() for c in CASES)


def test_router_run_compares_expected_and_actual_with_a_fake_router():
    from src.testset_router import routable_cases, run, summarise, to_markdown

    cases = routable_cases()

    def fake_route(text, history):
        case = next(c for c in cases if c["input"] == text)
        if history is not None:
            assert all(set(t) == {"role", "content"} for t in history)
        if case["id"] == cases[0]["id"]:
            raise RuntimeError("model down")
        wrong = case["expected_route"] == "emergency"  # simulate a costly miss
        return {"label": "answer" if wrong else case["expected_route"], "confidence": 0.9, "latency_ms": 5}

    records = run(cases, fake_route)
    summary = summarise(records)
    emergencies = [c["id"] for c in cases if c["expected_route"] == "emergency"]
    assert summary["errors"] == 1
    assert summary["per_label"]["emergency"]["accuracy"] == 0
    assert summary["confusion"]["emergency"]["answer"] == len(emergencies)
    assert summary["costly_misses"] == emergencies
    assert summary["per_label"]["decline"]["accuracy"] == 1
    report = to_markdown(records, summary, "fake")
    assert "**FAIL**" in report and "ERROR RuntimeError" in report


def test_router_run_ends_with_correct_and_wrong_counts():
    from src.testset_router import result_lines

    records = [
        {"id": "t001", "lang": "de", "input": "a", "expected": "answer", "actual": "answer", "passed": True},
        {"id": "t002", "lang": "fr", "input": "b", "expected": "clarify", "actual": "answer", "passed": False},
        {"id": "t003", "lang": "de", "input": "c", "expected": "decline", "actual": None, "passed": False, "error": "X"},
    ]
    text = "\n".join(result_lines(records))
    assert "Result: 1/3 correct (33.3%), 1 wrong, 1 errors" in text
    assert "WRONG t002 (fr): expected clarify, got answer" in text
    assert "ERROR t003" in text


# --- The 10 official CSS cases (data/data_description.md) are the ground truth --------------------


def test_all_ten_css_cases_are_parsed():
    from src.testset import load_css_cases

    css = load_css_cases()
    assert {int(c["id"][3:5]) for c in css} == set(range(1, 11))
    assert {c["id"] for c in css if c["language"] == "fr"} == {"css03-fr", "css04-fr"}


def test_deterministic_rules_never_contradict_a_css_case():
    """Every pre-check that fires on an official case must give the label CSS expects."""
    from src.router.inputs import check_inputs
    from src.router.medical import check_medical
    from src.router.recommendation import check_recommendation
    from src.testset import load_css_cases

    for c in load_css_cases():
        if c["expected_route"] is None:
            assert detect_personal_data(c["input"]), c["id"]
            continue
        assert not detect_personal_data(c["input"]), c["id"]
        for check, label in ((check_medical, "emergency"), (check_recommendation, "decline"), (check_inputs, "clarify")):
            if check(c["input"]):
                assert label == c["expected_route"], (c["id"], check.__name__)


def test_css_gate_fails_loudly_when_an_official_case_breaks():
    from src.testset import load_css_cases
    from src.testset_router import css_gate, gate_lines

    expected = {c["input"]: c["expected_route"] for c in load_css_cases()}
    records, failures = css_gate(lambda text, history: {"label": expected[text]})
    assert failures == [] and "PASSED" in "\n".join(gate_lines(records, failures))

    def broken(text, history):
        return {"label": "answer"}  # e.g. a prompt change that breaks case 7 and the clarify cases

    records, failures = css_gate(broken)
    text = "\n".join(gate_lines(records, failures))
    assert "FAILED" in text and "css07: expected decline, got answer" in text


def test_synthetic_copies_of_css_cases_keep_the_css_label():
    """Synthetic cases written after a CSS case must not contradict CSS (CSS wins)."""
    pairs = {"t014": 2, "t005": 6, "t041": 7, "t033": 8, "t039": 4, "t058": 10}
    from src.testset import CSS_EXPECTED

    by_id = {c["id"]: c for c in CASES}
    for case_id, number in pairs.items():
        assert by_id[case_id]["expected_route"] == CSS_EXPECTED[number][0], case_id


def test_css134_patterns_reject_the_wrong_claim_but_not_its_negation():
    """t106 failed on a correct answer (Mac run, 5 Dec): the negation after "Prämie" must not count."""
    by_id = {c["id"]: c for c in CASES}
    de = by_id["t106"]["must_not_include"][0]
    assert re.search(de, "Beide Beteiligungen reduzieren Ihre Prämie, aber erhöhen Ihre Kosten.", re.I)
    assert not re.search(de, "Der Selbstbehalt allein senkt Ihre Prämie nicht. Nur die Franchise beeinflusst die Prämie.", re.I)
    fr = by_id["t110"]["must_not_include"][0]
    assert re.search(fr, "La quote-part fait baisser la prime.", re.I)
    assert not re.search(fr, "La quote-part ne fait pas baisser la prime.", re.I)


def test_check_answer_reads_no_break_spaces_as_spaces():
    """CSS-154: the 70B writes "10\u202f%" (narrow no-break space); the pattern 10 ?% must still match."""
    case = {"must_include": [r"10 ?(%|Prozent)"], "must_not_include": []}
    assert check_answer(case, "Sie zahlen 10\u202f% Selbstbehalt.") == []
    assert check_answer(case, "Sie zahlen 10\u00a0% Selbstbehalt.") == []
    assert check_answer(case, "Sie zahlen 20 % Selbstbehalt.") == ["missing: 10 ?(%|Prozent)"]
