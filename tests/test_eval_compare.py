"""src.eval_compare: summary and per-case differences of answer_eval runs (CSS-99, CSS-101)."""
import json

from src.eval_compare import differences, load, main, summary


def _case(cid, set_, passed, behaviour="answer", steps=(("8b", 1.9), ("70b", 6.0)), seconds=8.0):
    return {"id": cid, "set": set_, "passed": passed, "behaviour": behaviour, "seconds": seconds,
            "text_failures": [] if passed else ["missing 'Franchise'"],
            "timings": [{"step": s, "s": v} for s, v in steps]}


def test_compare_two_runs(tmp_path, capsys):
    base = {"cases": [_case("T1", "official", True), _case("t002", "synthetic", True)]}
    skip = {"cases": [_case("T1", "official", True),
                      _case("t002", "synthetic", False, steps=(("70b", 5.0), ("70b", 4.0)), seconds=9.5)]}
    a, b = tmp_path / "off.json", tmp_path / "on.json"
    a.write_text(json.dumps(base)), b.write_text(json.dumps(skip))
    table = summary([("off", load(a)), ("on", load(b))])
    assert "| off | 1/1 | 1/1 | 2 | 2 (0 cases with 2) | 6.0 / 6.0 | 8.0 / 8.0 | 0 |" in table
    assert "| on | 1/1 | 0/1 | 1 | 3 (1 cases with 2) | 5.0 / 6.0 | 8.8 / 9.5 | 0 |" in table
    diff = differences(load(a), load(b))
    assert diff == ["- t002: ok -> FAIL, 8B calls 1 -> 0, missing 'Franchise'"]
    main([str(a), str(b)])
    assert "1 case(s) differ" in capsys.readouterr().out
