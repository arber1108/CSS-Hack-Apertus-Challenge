"""Live trace for /pipeline (src/trace.py): off by default, events in pipeline order when on, nothing kept."""

from fastapi.testclient import TestClient

from src import trace
from src.answer import respond
from src.api.main import app
from tests.test_answer import CALC_T2, GOOD_T2, T2, llm, router


def collect(monkeypatch, fn):
    monkeypatch.setenv("PIPELINE_TRACE", "1")
    q = trace.subscribe()
    try:
        with trace.turn("test", text="x"):
            fn()
    finally:
        trace.unsubscribe(q)
    events = []
    while not q.empty():
        events.append(q.get_nowait())
    return events


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("PIPELINE_TRACE", raising=False)
    q = trace.subscribe()
    try:
        assert trace.begin("answer", text="x") is None
        respond(T2, "de", llm=llm(CALC_T2, GOOD_T2), router=router("answer"))
        trace.end()
    finally:
        trace.unsubscribe(q)
    assert q.empty()


def test_calculation_turn_in_pipeline_order(monkeypatch):
    events = collect(monkeypatch, lambda: respond(T2, "de", llm=llm(CALC_T2, GOOD_T2), router=router("answer")))
    kinds = [e["kind"] for e in events]
    order = ["turn_start", "input", "input_ok", "router", "calculator", "sources", "draft", "turn_end"]
    assert [k for k in kinds if k in order] == order
    steps = [e["step"] for e in events if e["kind"] == "step_end"]
    assert steps[0] == "router" and "search" in steps and steps[-1] == "70b"
    assert len({e["turn"] for e in events}) == 1
    calc = next(e for e in events if e["kind"] == "calculator")
    assert calc["ok"] and calc["output"]["insured_pays"] == "370.00"


def test_fixed_reply_stops_at_the_input_checks(monkeypatch):
    fake_router = router("answer")
    events = collect(monkeypatch, lambda: respond("Ich will mit einem Menschen reden.", "de", llm=llm(), router=fake_router))
    stop = next(e for e in events if e["kind"] == "stop")
    assert stop["stage"] == "input" and stop["reason"] == "caller_request"
    assert not any(e["kind"] in ("input_ok", "router", "step_start") for e in events)


def test_router_clarify_stops_after_the_router(monkeypatch):
    events = collect(monkeypatch, lambda: respond("Rechnig?", "de", llm=llm(), router=router("clarify")))
    stop = next(e for e in events if e["kind"] == "stop")
    assert stop["stage"] == "router" and stop["route"] == "clarify"


def test_endpoints_404_when_off(monkeypatch):
    monkeypatch.delenv("PIPELINE_TRACE", raising=False)
    client = TestClient(app)
    assert client.get("/pipeline").status_code == 404
    assert client.get("/api/trace").status_code == 404


def test_page_served_when_on(monkeypatch):
    monkeypatch.setenv("PIPELINE_TRACE", "1")
    page = TestClient(app).get("/pipeline")
    assert page.status_code == 200 and "/api/trace" in page.text
    assert "http://" not in page.text.replace("http://www.w3.org/2000/svg", "")  # no CDN, no external font


def test_no_listener_no_work(monkeypatch):
    monkeypatch.setenv("PIPELINE_TRACE", "1")
    assert trace.listeners() == 0
    with trace.turn("test"):
        trace.emit("input")  # dropped at once: nothing is buffered
    assert trace.listeners() == 0
