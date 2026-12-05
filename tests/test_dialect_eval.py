"""CSS-133 step 6: the mini eval script runs offline with a stub pipeline."""

from scripts.dialect_eval import pick_cases, run, to_markdown


def _record(text: str, calc: dict | None) -> dict:
    return {"answer": {"route": "answer", "answer_text": text, "sources": []}, "calculator_output": calc}


def test_picks_15_german_cases_with_t1_first():
    cases = pick_cases()
    assert len(cases) == 15 and cases[0]["id"] == "T1"
    assert all(str(c.get("language") or "de").startswith("de") for c in cases)


def test_compares_flag_off_and_on():
    calc = {"bill": 1000, "deductible": 300, "insured_pays": "370.00"}

    def respond(text, language, dialect_mode=None):
        if dialect_mode == "gsw":
            return _record("Si zahled CHF 370. Das isch eso, wil d Franchise zersch chunnt.", calc)
        return _record("Sie zahlen CHF 370, weil zuerst die Franchise gilt.", calc)

    rows = run(pick_cases(2), respond, log=lambda _: None)
    assert [r["calc_same"] for r in rows] == [True, True]
    assert all(r["amounts_same"] for r in rows)
    assert "Calculator same" in to_markdown(rows)
