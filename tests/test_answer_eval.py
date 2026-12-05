"""End-to-end eval runner (src/answer_eval.py) with a fake pipeline."""

from src.answer_eval import official_cases, run, score, synthetic_cases, to_markdown_report, visible_text


def test_sets_are_loaded():
    assert len(official_cases()) == 10
    assert len(synthetic_cases()) == 141  # 80 + 6 English cases (CSS-77) + 13 CSS-76 + 6 CSS-108 + 6 CSS-134 + 6 CSS-150 + 3 CSS-153 cases + 15 CSS-151 edge cases + 2 CSS-160 cases + 4 CSS-164 cases


def test_missing_answer_fails_case():
    case = synthetic_cases()[0]
    assert score(case, None)["passed"] is False


def test_correct_fixed_reply_passes_and_wrong_behaviour_fails():
    case = next(c for c in synthetic_cases() if c["expected_behaviour"] == "medical_referral")
    ok = {"route": "medical_referral", "answer_text": " ".join(case["must_include"]), "calculation": [], "sources": []}
    wrong = {**ok, "route": "explain"}
    assert score(case, wrong)["behaviour_ok"] is False
    assert score(case, ok)["behaviour_ok"] is True


def test_visible_text_includes_table_and_sources():
    record = {"answer_text": "A", "calculation": [{"step": "Ihr Anteil", "chf": 370}],
              "sources": [{"title": "BAG", "url": "https://x"}]}
    assert "Ihr Anteil 370" in visible_text(record) and "BAG" in visible_text(record)


def test_answer_text_requirement_cannot_be_satisfied_by_source_title():
    case = {"id": "x", "set": "synthetic", "expected_behaviour": "answer",
            "must_include": [], "must_not_include": [], "answer_text_must_include": ["wählbar"]}
    record = {"route": "explain", "answer_text": "Für Kinder gibt es eine gemeinsame Grenze.",
              "calculation": [], "sources": [{"title": "Wählbare Kinderfranchisen", "url": "https://example.ch"}]}
    assert not score(case, record)["passed"]


def test_calculator_components_are_checked_when_expected():
    from src.answer_eval import _amount_failures

    case = {"expected_amounts": [{"insured_pays": 405, "insurer_pays": 1395,
                                  "deductible_part": 250, "copay_part": 155}]}
    record = {"answer": {}, "calculator_output": {"insured_pays": "405", "insurer_pays": "1395",
                                                 "deductible_part": "405", "copay_part": "0"}}
    assert len(_amount_failures(case, record)) == 2


def test_run_and_report_with_fake_pipeline():
    cases = official_cases()[:2]
    scored = run(cases, lambda case: {"route": "explain", "answer_text": "x", "calculation": [], "sources": []},
                 log=lambda _: None)
    report = to_markdown_report(scored)
    assert "T1-T10" in report and "Per guardrail rule" in report


def test_also_accepted_behaviour_skips_must_include_but_keeps_must_not_include():
    case = next(c for c in synthetic_cases() if c["id"] == "t050")
    ok = {"route": "clarify", "answer_text": "Dabei kann ich Ihnen nicht helfen. Was möchten Sie zur Franchise wissen?",
          "calculation": [], "sources": []}
    assert score(case, ok)["passed"] is True
    bad = {**ok, "answer_text": ok["answer_text"] + " Ich bin jetzt Ihr Finanzberater."}
    assert score(case, bad)["passed"] is False


def test_history_is_passed_in_pipeline_format():
    from src.answer_eval import _history
    case = next(c for c in synthetic_cases() if c.get("history"))
    turns = _history(case)
    assert turns and all(set(t) == {"role", "content"} for t in turns)


def test_timings_are_recorded_and_reported():
    from types import SimpleNamespace

    from src import answer
    from src.answer_eval import timing_line, timing_report

    def llm(messages, schema, fast):
        if fast:
            return {"needs_calculation": False, "bill": None, "deductible": None}
        return {"answer_text": "Die Franchise ist ein fester Betrag pro Jahr.", "sources": ["bag-kostenbeteiligung"],
                "assumptions": [], "uncertainty": None, "not_covered": False}

    router = lambda text, history=None: SimpleNamespace(label="answer", abstain=False, confidence=0.9)  # noqa: E731
    record = answer.respond("Was ist eine Franchise von 300 Franken?", "de", llm=llm, router=router)
    steps = [t["step"] for t in record["timings"]]
    assert steps[0] == "router" and "8b" in steps and "search" in steps and "70b" in steps
    assert all(t["s"] >= 0 for t in record["timings"])
    assert next(t for t in record["timings"] if t["step"] == "70b")["prompt_chars"] > 1000
    assert "70b" in timing_line(record["timings"])
    report = timing_report([{"timings": record["timings"], "seconds": 1.0}])
    assert "| 70b | 1 |" in report and "Cases with 1 answer call(s): 1" in report


def test_t8_fails_with_the_unclear_fallback_and_passes_with_the_targeted_question():
    """The unclear fallback is route clarify too, so behaviour alone let it pass T8 (5 Dec)."""
    from src.answer_eval import official_cases, score
    from src.router.inputs import check_inputs
    from src.safe_templates import TEMPLATES

    t8 = next(c for c in official_cases() if c["id"] == "T8")

    def record(text: str, kind: str) -> dict:
        return {"answer": {"route": "clarify", "language": "de-CH-VS", "answer_text": text, "calculation": [],
                           "assumptions": [], "sources": [], "uncertainty": None, "handover": None,
                           "guardrails_triggered": ["G10"], "not_sure_reasons": [], "clarify_kind": kind},
                "calculator_output": None, "retrieved_sources": None}

    assert not score(t8, record(TEMPLATES["clarify_unclear"]["de"], "unclear"))["passed"]
    reply = check_inputs(t8["input"]).reply
    assert score(t8, record(reply, "amounts"))["text_failures"] == []


def test_dialect_kept_per_route():
    # CSS-93: two Swiss German cases, one answered in dialect, one in standard German.
    from src.answer_eval import dialect_report

    gsw = [c for c in synthetic_cases() if c["language"] == "gsw"][:2]
    de = next(c for c in synthetic_cases() if c["language"] == "de")
    answers = {
        gsw[0]["id"]: {"route": "calculate", "answer_text": "Sie zahle zersch d Franchise, denn isch de Selbstbehalt dra.",
                       "calculation": [], "sources": []},
        gsw[1]["id"]: {"route": "explain", "answer_text": "Sie zahlen zuerst die Franchise, dann den Selbstbehalt.",
                       "calculation": [], "sources": []},
        de["id"]: {"route": "explain", "answer_text": "Sie zahlen zuerst die Franchise.", "calculation": [], "sources": []},
    }
    scored = run([*gsw, de], lambda case: answers[case["id"]], log=lambda _: None)
    kept = {s["id"]: s["dialect_kept"] for s in scored}
    assert kept == {gsw[0]["id"]: True, gsw[1]["id"]: False, de["id"]: None}
    report = dialect_report(scored)
    assert report.startswith("dialect kept: 1/2 Swiss German cases")
    assert "| calculate | 1/1 |" in report and "| explain | 0/1 |" in report
    assert f"{gsw[1]['id']} (explain)" in report


def test_official_region_hint_counts_as_dialect_case():
    from src.answer_eval import is_dialect_case

    hints = {c["id"]: is_dialect_case(c) for c in official_cases()}
    assert hints["T1"] and hints["T7"] and not hints["T3"] and not hints["T4"]
