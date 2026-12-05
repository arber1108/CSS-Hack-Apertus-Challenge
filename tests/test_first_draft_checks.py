"""scripts/first_draft_checks.py records every checked draft of a turn (CSS-60)."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("first_draft_checks",
                                              Path(__file__).parents[1] / "scripts" / "first_draft_checks.py")
fdc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fdc)


def test_drafts_of_records_each_check(monkeypatch, capsys):
    from src import answer as pipeline
    from src import guardrails

    def fake_respond(text, lang=None, **kw):
        first = guardrails.check_answer({"answer_text": "Sie zahlen CHF 999.", "route": "calculate"})
        second = guardrails.check_answer({"answer_text": "ok", "route": "explain"})
        return {"answer": {**second, "route": "explain"}, "first": first}

    monkeypatch.setattr(pipeline, "respond", fake_respond)
    drafts, final = fdc.drafts_of(fdc.load_case("T2"))
    assert len(drafts) == 2 and final["route"] == "explain"
    assert guardrails.check_answer is not None and guardrails.check_answer.__name__ == "check_answer"
    assert fdc.main(["T2", "--runs", "1", "--text"]) == 0
    out = capsys.readouterr().out
    assert "draft 1:" in out and "draft 2:" in out and "T2: failed checks over 1 run(s)" in out
