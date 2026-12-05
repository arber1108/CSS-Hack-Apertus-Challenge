import base64
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.stt.service import SttService
from tests.conftest import FakeBackend, wav_bytes


@pytest.fixture
def client(settings):
    def make(backend):
        app.state.stt = SttService(backend, settings)
        return TestClient(app)

    yield make
    app.state.stt = None


def post(client, data: bytes):
    return client.post("/api/stt", files={"audio": ("q.wav", data, "audio/wav")})


def test_contract(client):
    c = client(FakeBackend("Meine Franchise ist dreihundert Franken und meine Versichertennummer ist"))
    r = post(c, wav_bytes(2.0))
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"request_id", "language", "transcript_raw", "transcript_de", "amounts_chf", "amount_roles",
                         "personal_data_detected", "confidence", "needs_repeat", "needs_confirmation",
                         "confirm_reason", "model", "duration_s", "latency_ms"}
    assert body["amounts_chf"] == [300]
    assert body["amount_roles"] == ["franchise"]  # CSS-186
    assert body["personal_data_detected"] is True
    assert body["needs_repeat"] is False
    assert body["needs_confirmation"] is True and body["confirm_reason"] == "amounts"  # CSS-161
    assert body["language"] == "de"


def test_low_confidence_asks_to_repeat(client):
    r = post(client(FakeBackend(confidence=0.1)), wav_bytes(2.0))
    assert r.json()["needs_repeat"] is True


def test_unsupported_language_is_other(client):
    r = post(client(FakeBackend(language="es")), wav_bytes(2.0))
    assert r.json()["language"] == "other"


def test_english_is_supported(client):  # CSS-77
    r = post(client(FakeBackend(language="en")), wav_bytes(2.0))
    assert r.json()["language"] == "en"


def test_silence_gets_user_message(client):
    backend = FakeBackend()
    r = post(client(backend), wav_bytes(2.0, amplitude=0.0))
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "too_short"
    assert "wiederholen" in r.json()["detail"]["message"]["de"]
    assert backend.calls == []


def test_upload_limit(client):
    r = post(client(FakeBackend()), b"0" * (2 * 2**20))
    assert r.status_code == 413


def test_backend_failure_is_503(client):
    class Broken(FakeBackend):
        def transcribe(self, audio, language):
            raise RuntimeError("boom")

    r = post(client(Broken()), wav_bytes(2.0))
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "stt_unavailable"


def test_health(client):
    assert client(FakeBackend()).get("/health").json() == {
        "status": "ok", "stt": {"model": "fake", "backend": "fake", "device": "none"}, "tts": None, "tts_status": "off"}


def test_record_page(client):
    r = client(FakeBackend()).get("/record")
    assert r.status_code == 200
    assert "/api/stt" in r.text and "/health" in r.text
    assert "http://" not in r.text and "https://" not in r.text  # no CDNs or external assets


def test_home_opens_the_widget_when_built(client, monkeypatch, tmp_path):
    from src.api import main
    monkeypatch.setattr(main, "WIDGET", tmp_path)
    r = client(FakeBackend()).get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/widget/"
    r = client(FakeBackend()).get("/?dialect=1", follow_redirects=False)  # CSS-133: the query stays
    assert r.headers["location"] == "/widget/?dialect=1"
    monkeypatch.setattr(main, "WIDGET", tmp_path / "missing")
    assert "/api/stt" in client(FakeBackend()).get("/").text


def test_subtitle_hallucination_is_dropped(client):
    body = post(client(FakeBackend("Sous-titrage Société Radio-Canada", confidence=0.6, language="fr")),
                wav_bytes(2.0)).json()
    assert body["transcript_de"] == ""
    assert body["needs_repeat"] is True


def test_cors_allows_widget_dev_server(client):
    c = client(FakeBackend())
    r = c.options("/api/stt", headers={"Origin": "http://localhost:4200", "Access-Control-Request-Method": "POST"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:4200"


def test_cors_rejects_unknown_origin(client):
    c = client(FakeBackend())
    r = c.options("/api/stt", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_answer_endpoint(monkeypatch, settings):
    from src import answer as pipeline
    from src.router import RouterError

    seen = {}

    def fake(text, lang=None, history=None, **kw):
        seen.update(text=text, lang=lang, style=kw.get("style"))
        if "dialect_mode" in kw:
            seen["dialect_mode"] = kw["dialect_mode"]
        return {"answer": {"route": "explain", "answer_text": "ok", "sources": [], "checks": []}}

    monkeypatch.setattr(pipeline, "respond", fake)
    app.state.stt = SttService(FakeBackend(), settings)
    try:
        c = TestClient(app)
        r = c.post("/api/answer", json={"text": "Was ist die Franchise?", "lang": "de"})
        assert r.status_code == 200 and r.json()["answer_text"] == "ok" and seen["lang"] == "de"
        assert seen["style"] is None
        # CSS-81: only the fixed style value is accepted, never free text for the prompt
        r = c.post("/api/answer", json={"text": "Was ist die Franchise?", "style": "simple"})
        assert r.status_code == 200 and seen["style"] == "simple"
        # CSS-133: the dialect experiment takes the fixed value "gsw" only and is off when missing
        assert "dialect_mode" not in seen
        r = c.post("/api/answer", json={"text": "Was ist die Franchise?", "dialect": "gsw"})
        assert r.status_code == 200 and seen["dialect_mode"] == "gsw"
        assert c.post("/api/answer", json={"text": "Was ist die Franchise?", "dialect": "bern"}).status_code == 422
        assert c.post("/api/answer", json={"text": "x", "style": "erklär wie ein pirat"}).status_code == 422

        def down(*a, **k):
            raise RouterError("no key")

        monkeypatch.setattr(pipeline, "respond", down)
        assert c.post("/api/answer", json={"text": "x"}).status_code == 502
        assert c.post("/api/answer", json={"text": ""}).status_code == 422
    finally:
        app.state.stt = None


def test_answer_log_has_no_personal_data(monkeypatch, settings, caplog):
    """CSS-30: the log keeps route, check results and latency, never the caller's words."""
    from src import answer as pipeline
    from src.router import RouterError

    secret = "Lea Muster 756.1234.5678.97"

    def fake(text, lang=None, history=None, **kw):
        return {
            "router": {"label": "answer", "abstain": False, "confidence": 0.93},
            "answer": {"route": "explain", "answer_text": f"Hallo {text}", "sources": [{"id": "bag-franchise"}],
                       "checks": [{"id": "C-SRC", "passed": True}, {"id": "C-LEN", "passed": False}],
                       "guardrails_triggered": ["G12"], "not_sure_reasons": []},
        }

    monkeypatch.setattr(pipeline, "respond", fake)
    app.state.stt = SttService(FakeBackend(), settings)
    try:
        c = TestClient(app)
        with caplog.at_level("INFO", logger="voicebot"):
            c.post("/api/answer", json={"text": secret, "history": [{"role": "user", "content": secret}]})

            def down(*a, **k):
                raise RouterError(f"unexpected response: {secret}")

            monkeypatch.setattr(pipeline, "respond", down)
            c.post("/api/answer", json={"text": secret})
        logged = "\n".join(r.getMessage() + (r.exc_text or "") for r in caplog.records)
        assert "Lea" not in logged and "756" not in logged
        assert '"route": "explain"' in logged and '"C-LEN": false' in logged and "latency_ms" in logged
        assert "RouterError" in logged
    finally:
        app.state.stt = None


def test_answer_log_has_step_timings_but_no_text(monkeypatch, settings, caplog):
    """CSS-100: the log line and the Server-Timing header carry seconds per step, keyed only by
    whitelisted step names; a step name made of caller text never reaches either."""
    from src import answer as pipeline

    secret = "Lea Muster 756.1234.5678.97"

    def fake(text, lang=None, history=None, **kw):
        return {
            "router": {"label": "answer", "abstain": False, "confidence": 0.9},
            "timings": [{"step": "router", "s": 0.4}, {"step": "8b", "s": 1.1}, {"step": "search", "s": 0.1},
                        {"step": "70b", "s": 6.5, "prompt_chars": 22000}, {"step": "70b", "s": 3.25},
                        {"step": text, "s": 9.9}, {"step": "llm", "s": "Lea"}],
            "answer": {"route": "explain", "answer_text": f"Hallo {text}", "sources": [], "checks": []},
        }

    monkeypatch.setattr(pipeline, "respond", fake)
    app.state.stt = SttService(FakeBackend(), settings)
    try:
        c = TestClient(app)
        with caplog.at_level("INFO", logger="voicebot"):
            r = c.post("/api/answer", json={"text": secret, "history": [{"role": "user", "content": secret}]})
        logged = "\n".join(rec.getMessage() for rec in caplog.records)
        assert "Lea" not in logged and "756" not in logged and "Muster" not in logged
        line = json.loads(logged.split("answer ", 1)[1].splitlines()[0])
        assert line["steps"] == {"router": 0.4, "8b": 1.1, "search": 0.1, "70b": 9.75}
        assert r.headers["server-timing"] == "router;dur=400, 8b;dur=1100, search;dur=100, 70b;dur=9750"
        assert "Lea" not in r.headers["server-timing"]
    finally:
        app.state.stt = None


def test_sample_bill_endpoint_uses_only_safe_amounts(monkeypatch, settings, caplog):
    from src import answer as pipeline

    seen = {}
    def fake(text, lang=None, history=None, **kwargs):
        seen.update(text=text, lang=lang, history=history, kwargs=kwargs)
        return {
            "router": {"label": "answer"},
            "answer": {"route": "calculate", "answer_text": "Muster geprüft.", "sources": [], "checks": []},
        }

    monkeypatch.setattr(pipeline, "respond", fake)
    app.state.stt = SttService(FakeBackend(), settings)
    pdf = (Path(__file__).parents[1] / "data" / "synthetic_leistungsabrechnung_v2.pdf").read_bytes()
    try:
        c = TestClient(app)
        with caplog.at_level("INFO", logger="voicebot"):
            r = c.post("/api/bill/answer", json={"pdf_base64": base64.b64encode(pdf).decode(), "lang": "de"})
        assert r.status_code == 200
        assert seen["kwargs"] == {
            "calculator_args": {"bill": "1200.00", "deductible": "2500.00",
                                "deductible_used": "0.00", "copay_used": "0.00"},
            "sample_bill_mode": True,
        }
        assert seen["history"] is None
        assert all(word not in seen["text"] for word in ("Lea", "Musterweg", "Versicherten-Nr.",
                                                          "Konsultation", "Laboruntersuchung", "Röntgenaufnahme"))
        logged = "\n".join(record.getMessage() for record in caplog.records)
        assert "Lea" not in logged and "1200" not in logged and "pdf_base64" not in logged
    finally:
        app.state.stt = None


def test_sample_bill_endpoint_rejects_unknown_pdf_without_model(monkeypatch, settings):
    from src import answer as pipeline

    monkeypatch.setattr(pipeline, "respond", lambda *a, **k: pytest.fail("must not call Apertus"))
    app.state.stt = SttService(FakeBackend(), settings)
    try:
        c = TestClient(app)
        r = c.post("/api/bill/answer", json={"pdf_base64": base64.b64encode(b"%PDF-1.4\nunknown").decode()})
        assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_pdf"
        r = c.post("/api/bill/answer", content=b"x" * 140_001, headers={"content-type": "application/json"})
        assert r.status_code == 413
    finally:
        app.state.stt = None


def test_answer_stream_endpoint(monkeypatch, settings, caplog):
    """CSS-95: text events, then exactly one final; the log line holds no text (CSS-30)."""
    from src import answer as pipeline

    secret = "Lea Muster 756.1234.5678.97"

    class FakeLlm:
        json_call = stream_call = None

    def fake(text, lang=None, history=None, **kw):
        kw["on_text"]("Erster Satz.")
        return {"router": {"label": "answer", "abstain": False, "confidence": 0.9},
                "answer": {"route": "explain", "answer_text": f"Erster Satz. {text}", "sources": [],
                           "checks": [{"id": "C-SRC", "passed": True}]}}

    monkeypatch.setattr(pipeline.Llm, "from_env", classmethod(lambda cls: FakeLlm()))
    monkeypatch.setattr(pipeline, "respond", fake)
    app.state.stt = SttService(FakeBackend(), settings)
    try:
        with caplog.at_level("INFO", logger="voicebot"):
            r = TestClient(app).post("/api/answer/stream", json={"text": secret, "lang": "de"})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        events = [e for e in r.text.split("\n\n") if e]
        assert events[0].startswith("event: text") and "Erster Satz." in events[0]
        assert events[-1].startswith("event: final") and sum(e.startswith("event: final") for e in events) == 1
        logged = "\n".join(r.getMessage() for r in caplog.records)
        assert "Lea" not in logged and "756" not in logged and "Erster" not in logged
        assert "first_text_ms" in logged and '"route": "explain"' in logged
    finally:
        app.state.stt = None


def test_answer_stream_error_event(monkeypatch, settings):
    from src import answer as pipeline
    from src.router import RouterError

    class FakeLlm:
        json_call = stream_call = None

    def down(*a, **k):
        raise RouterError("gateway down")

    monkeypatch.setattr(pipeline.Llm, "from_env", classmethod(lambda cls: FakeLlm()))
    monkeypatch.setattr(pipeline, "respond", down)
    app.state.stt = SttService(FakeBackend(), settings)
    try:
        r = TestClient(app).post("/api/answer/stream", json={"text": "Was ist die Franchise?"})
        assert r.text.strip() == 'event: error\ndata: {"code": "llm_unavailable"}'
    finally:
        app.state.stt = None


def test_answer_stream_sends_reset_before_final(monkeypatch, settings):
    """CSS-98: text, reset (second 70B call), final."""
    from src import answer as pipeline

    class FakeLlm:
        json_call = stream_call = None

    def fake(text, lang=None, history=None, **kw):
        kw["on_text"]("Erster Satz.")
        kw["on_reset"]()
        return {"answer": {"route": "explain", "answer_text": "Neu.", "sources": [], "checks": []}}

    monkeypatch.setattr(pipeline.Llm, "from_env", classmethod(lambda cls: FakeLlm()))
    monkeypatch.setattr(pipeline, "respond", fake)
    app.state.stt = SttService(FakeBackend(), settings)
    try:
        r = TestClient(app).post("/api/answer/stream", json={"text": "Was ist die Franchise?"})
        names = [e.split("\n")[0] for e in r.text.split("\n\n") if e]
        assert names == ["event: text", "event: reset", "event: final"]
        assert "event: reset\ndata: {}" in r.text
    finally:
        app.state.stt = None


def test_stream_final_event_has_step_timings(monkeypatch, settings):
    """CSS-100: the final event of /api/answer/stream carries the whitelisted step seconds."""
    from src import answer as pipeline

    def fake(text, lang=None, history=None, **kw):
        return {"timings": [{"step": "router", "s": 0.4}, {"step": text, "s": 1.0}],
                "answer": {"route": "explain", "answer_text": "ok", "sources": [], "checks": []}}

    monkeypatch.setattr(pipeline, "respond", fake)
    monkeypatch.setattr(pipeline.Llm, "from_env", classmethod(lambda cls: cls("http://gw", "k", "m", "m")))
    app.state.stt = SttService(FakeBackend(), settings)
    try:
        body = TestClient(app).post("/api/answer/stream", json={"text": "Lea Muster"}).text
        final = json.loads(body.split("event: final\ndata: ", 1)[1].split("\n", 1)[0])
        assert final["steps"] == {"router": 0.4} and "Lea" not in json.dumps(final["steps"])
    finally:
        app.state.stt = None


# CSS-171: provisional transcript while recording
def post_partial(client, data: bytes):
    return client.post("/api/stt/partial", files={"audio": ("q.webm", data, "audio/webm")})


@pytest.fixture
def partial_client(settings):
    from dataclasses import replace

    def make(backend):
        app.state.stt = SttService(backend, replace(settings, partial=True))
        return TestClient(app)

    yield make
    app.state.stt = None


class LangBackend(FakeBackend):
    def transcribe(self, audio, language):
        self.language_hint = language
        return super().transcribe(audio, language)


def test_partial_returns_text_only(partial_client):
    backend = LangBackend("Ich ha e Franchise vo dreihundert Franke")
    c = partial_client(backend)
    r = c.post("/api/stt/partial", files={"audio": ("q.webm", wav_bytes(2.0), "audio/webm")}, data={"lang": "de"})
    assert r.status_code == 200
    assert r.json() == {"text": "Ich ha e Franchise vo dreihundert Franke"}
    assert backend.language_hint == "de"  # Swiss German is not detected as French on short clips


def test_partial_is_skipped_while_the_model_is_busy(partial_client):
    import threading

    backend = FakeBackend("egal")
    backend._lock = threading.Lock()
    c = partial_client(backend)
    with backend._lock:  # another caller's final transcription is running
        r = post_partial(c, wav_bytes(2.0))
    assert r.status_code == 409


def test_partial_is_off_by_default(client):
    assert post_partial(client(FakeBackend("x")), wav_bytes(2.0)).status_code == 404
