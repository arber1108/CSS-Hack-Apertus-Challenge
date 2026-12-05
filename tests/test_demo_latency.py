"""CSS-100: the demo latency script reads the Server-Timing header and the 10 CSS questions."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("demo_latency", Path(__file__).parents[1] / "scripts" / "demo_latency.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def test_parse_server_timing():
    assert demo.parse_server_timing("router;dur=412, 8b;dur=1900, 70b;dur=6900") == {
        "router": 0.41, "8b": 1.9, "70b": 6.9}
    assert demo.parse_server_timing(None) == {}
    assert demo.parse_server_timing("70b;dur=x, search") == {}


def test_official_questions_are_t1_to_t10():
    questions = demo.official_questions()
    assert [q["id"] for q in questions] == [f"T{n}" for n in range(1, 11)]
    assert all(q["text"] and q["lang"] for q in questions)


def test_table_and_summary():
    rows = [{"id": "T1", "status": 200, "route": "explain", "total": 7.8, "first": None,
             "steps": {"router": 0.4, "70b": 6.9}},
            {"id": "T2", "status": 502, "route": None, "total": 0.2, "first": None, "steps": {}}]
    assert "| T1 | explain | 7.8 | 0.4 | - | - | 6.9 |" in demo.table(rows, stream=False)
    assert "HTTP 502" in demo.table(rows, stream=False)
    assert "| 70b | 1 | 6.9 | 6.9 |" in demo.summary(rows, stream=False)
