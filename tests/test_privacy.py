"""Privacy tests (CSS-121, AGENTS.md rule 4): personal data never reaches a log, stdout or an error response,
and reaches the model's prompt only where documented. All endpoints, fake models, no network.

The personal data below is invented (test values from public format examples).
"""

from __future__ import annotations

import base64
import json
import logging
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src import answer as pipeline
from src.answer import recent_history, respond
from src.api.main import app, turn_log
from src.stt.service import SttService
from tests.conftest import Transcription
from src.tts.service import TtsService
from tests.conftest import FakeBackend, wav_bytes
from tests.test_tts_api import FakeTts, settings as tts_settings

NAME = "Anna Muster"
AHV = "756.1234.5678.97"
IBAN = "CH93 0076 2011 6238 5295 7"
PHONE = "+41 79 123 45 67"
EMAIL = "anna.muster@example.com"
PII = (NAME, AHV, IBAN, PHONE, EMAIL)
TEXT = f"Ich bin {NAME}, AHV {AHV}, IBAN {IBAN}, Tel. {PHONE}, Mail {EMAIL}. Was zahle ich bei 800 Franken?"
TURN_LOG_KEYS = {"route", "router_label", "router_confidence", "guardrails_triggered", "not_sure_reasons", "checks",
                 "source_ids", "latency_ms", "steps", "style"}


def fake_router(text, history=None):
    fake_router.seen.append((text, json.dumps(history or [], ensure_ascii=False)))
    return SimpleNamespace(label="answer", abstain=False, confidence=0.9)


def fake_llm(fail: Exception | None = None):
    def call(messages, schema, fast):
        call.prompts.append(json.dumps(messages, ensure_ascii=False))
        if fail:
            raise fail
        if fast:
            return {"needs_calculation": False, "bill": None, "deductible": None}
        return {"answer_text": "Die Franchise zahlen Sie zuerst selbst. Danach zahlen Sie 10 % Selbstbehalt.",
                "sources": ["bag-kostenbeteiligung"], "assumptions": [], "not_covered": False}
    call.prompts = []
    return call


@pytest.fixture
def api(monkeypatch):
    fake_router.seen = []
    llm = fake_llm()
    monkeypatch.setattr(pipeline, "respond", partial(respond, llm=llm, router=fake_router))

    class StreamLlm:  # /api/answer/stream builds its own client: give it the fake
        json_call = staticmethod(llm)

        @staticmethod
        def stream_call(messages, schema):
            yield json.dumps(llm(messages, schema, False))

    monkeypatch.setattr(pipeline.Llm, "from_env", classmethod(lambda cls: StreamLlm()))
    return TestClient(app, raise_server_exceptions=False), llm


def assert_no_pii(*texts: str):
    joined = "\n".join(texts)
    for value in PII:
        assert value not in joined, value
    assert "756.1234" not in joined and "0076 2011" not in joined


def logged(caplog, capsys) -> str:
    out = capsys.readouterr()
    return "\n".join([caplog.text, out.out, out.err])


# --- 2./3. every endpoint: nothing in logs or stdout --------------------------------------------------------------------
def test_answer_logs_only_the_whitelist(api, caplog, capsys):
    client, _ = api
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/answer", json={"text": TEXT, "lang": "de",
                                              "history": [{"role": "user", "content": TEXT}]})
    assert r.status_code == 200
    assert_no_pii(logged(caplog, capsys))
    lines = [rec.getMessage() for rec in caplog.records if rec.getMessage().startswith("answer ")]
    assert lines and set(json.loads(lines[0].removeprefix("answer "))) == TURN_LOG_KEYS


def test_answer_with_pii_is_handed_over_without_a_model_call(api):
    client, llm = api
    r = client.post("/api/answer", json={"text": TEXT, "lang": "de"})
    assert r.json()["route"] == "handover" and llm.prompts == []
    assert_no_pii(json.dumps(r.json(), ensure_ascii=False))


def test_stream_logs_only_the_whitelist(api, caplog, capsys):
    client, _ = api
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/answer/stream", json={"text": "Was ist die Franchise?", "lang": "de",
                                                     "history": [{"role": "user", "content": TEXT}]})
        time.sleep(0.2)
    assert r.status_code == 200 and "event: final" in r.text
    assert_no_pii(logged(caplog, capsys), r.text)
    lines = [rec.getMessage() for rec in caplog.records if rec.getMessage().startswith("answer ")]
    assert lines and set(json.loads(lines[0].removeprefix("answer "))) == TURN_LOG_KEYS | {"first_text_ms"}


def test_bill_upload_logs_nothing_of_the_question(api, caplog, capsys):
    client, _ = api
    pdf = base64.b64encode(Path("data/synthetic_leistungsabrechnung.pdf").read_bytes()).decode()
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/bill/answer", json={"pdf_base64": pdf, "text": f"Rechnung von {NAME}, {EMAIL}?"})
    assert r.status_code == 200
    assert_no_pii(logged(caplog, capsys))
    assert "Anna Beispiel" not in caplog.text


def test_stt_logs_no_transcript(settings, caplog, capsys):
    app.state.stt = SttService(FakeBackend(TEXT), settings)
    try:
        with caplog.at_level(logging.DEBUG):
            r = TestClient(app).post("/api/stt", files={"audio": ("a.wav", wav_bytes(2.0), "audio/wav")})
        assert r.status_code == 200
        assert_no_pii(logged(caplog, capsys))
    finally:
        app.state.stt = None


def test_stt_error_logs_only_the_type(settings, caplog, capsys):
    class Broken(FakeBackend):
        def transcribe(self, audio: np.ndarray, language: str | None) -> Transcription:
            raise RuntimeError(f"decoder failed on: {TEXT}")

    app.state.stt = SttService(Broken(), settings)
    try:
        with caplog.at_level(logging.DEBUG):
            r = TestClient(app, raise_server_exceptions=False).post(
                "/api/stt", files={"audio": ("a.wav", wav_bytes(2.0), "audio/wav")})
        assert r.status_code == 503
        assert_no_pii(logged(caplog, capsys), r.text)
        assert "STT failed: RuntimeError" in caplog.text
    finally:
        app.state.stt = None


def test_tts_logs_no_text(caplog, capsys):
    app.state.tts = TtsService(FakeTts(), tts_settings())
    try:
        with caplog.at_level(logging.DEBUG):
            r = TestClient(app).post("/api/tts", json={"text": f"Hallo {NAME}, Ihre Nummer {PHONE}.", "lang": "de"})
        assert r.status_code == 200
        assert_no_pii(logged(caplog, capsys))
    finally:
        app.state.tts = None


def test_tts_error_logs_only_the_type(caplog, capsys):
    class Broken(FakeTts):
        def stream(self, text, lang, voice):
            raise RuntimeError(f"cannot read: {text}")
            yield  # pragma: no cover

    app.state.tts = TtsService(Broken(), tts_settings())
    try:
        with caplog.at_level(logging.DEBUG):
            r = TestClient(app).post("/api/tts", json={"text": f"Hallo {NAME}.", "lang": "de"})
        assert r.status_code == 200
        assert_no_pii(logged(caplog, capsys))
    finally:
        app.state.tts = None


def test_turn_log_keeps_only_whitelisted_keys():
    record = {"answer": {"route": "explain", "answer_text": TEXT, "sources": [{"id": "x", "title": NAME}],
                         "checks": [{"id": "C-PII", "passed": True, "detail": NAME}], "handover": {"summary": NAME}},
              "router": {"label": "answer", "confidence": 0.9, "text": TEXT},
              "timings": [{"step": "70b", "s": 1.0}, {"step": NAME, "s": 1.0}], "transcript": TEXT}
    entry = turn_log(record, 10)
    assert set(entry) == TURN_LOG_KEYS
    assert_no_pii(json.dumps(entry, ensure_ascii=False))


# --- 4. validation errors do not echo the input -------------------------------------------------------------------------
@pytest.mark.parametrize("body", [
    {"text": TEXT + "x" * 2000},
    {"text": TEXT, "history": TEXT},
    {"text": TEXT, "history": [{"role": "user", "content": {"x": TEXT}}]},
    {"text": TEXT, "profile": {"deductible": TEXT}},
    {"text": TEXT, "style": TEXT},
    {"text": TEXT, "lang": TEXT},
])
@pytest.mark.parametrize("path", ["/api/answer", "/api/answer/stream"])
def test_validation_errors_do_not_echo_the_input(api, path, body):
    client, llm = api
    r = client.post(path, json=body)
    assert r.status_code == 422
    assert_no_pii(r.text)
    assert "input" not in json.dumps(r.json()["detail"])


def test_tts_validation_error_does_not_echo(caplog):
    app.state.tts = TtsService(FakeTts(), tts_settings())
    try:
        r = TestClient(app).post("/api/tts", json={"text": TEXT, "lang": ["de", NAME]})
        assert r.status_code == 422
        assert_no_pii(r.text)
    finally:
        app.state.tts = None


# --- 5. a model error: no user text in the log or the body ----------------------------------------------------------------
def test_model_error_leaks_no_text(monkeypatch, caplog, capsys):
    llm = fake_llm(fail=ValueError(f"cannot parse model output for: {NAME} {EMAIL}"))
    monkeypatch.setattr(pipeline, "respond", partial(respond, llm=llm, router=fake_router))
    client = TestClient(app, raise_server_exceptions=False)
    question = f"Mein Name ist {NAME}. Was ist die Franchise?"
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/answer", json={"text": question, "lang": "de"})
    assert r.status_code == 500 and r.json()["detail"]["code"] == "internal"
    assert_no_pii(logged(caplog, capsys), r.text)
    assert "answer failed: ValueError" in caplog.text


def test_router_error_leaks_no_text(monkeypatch, caplog, capsys):
    from src.router import RouterError

    def router_down(text, history=None):
        raise RouterError(f"gateway refused: {text}")

    monkeypatch.setattr(pipeline, "respond", partial(respond, llm=fake_llm(), router=router_down))
    question = f"Ich heisse {NAME}. Was ist die Franchise?"
    with caplog.at_level(logging.DEBUG):
        r = TestClient(app, raise_server_exceptions=False).post("/api/answer", json={"text": question})
    assert r.status_code == 502
    assert_no_pii(logged(caplog, capsys), r.text)


# --- 6. what reaches the model's prompt -----------------------------------------------------------------------------------
def test_identifiers_in_history_are_masked_before_any_prompt(api):
    client, llm = api
    history = [{"role": "user", "content": f"Meine AHV ist {AHV}, IBAN {IBAN}, Tel. {PHONE}"},
               {"role": "assistant", "content": "Bitte nennen Sie keine persönlichen Daten."}]
    r = client.post("/api/answer", json={"text": "Was ist die Franchise?", "lang": "de", "history": history})
    assert r.status_code == 200 and llm.prompts
    prompts = "\n".join(llm.prompts) + "\n".join(h for _, h in fake_router.seen)
    for value in (AHV, IBAN, PHONE):
        assert value not in prompts
    assert "[removed: personal data]" in prompts


def test_known_residual_a_name_in_history_reaches_the_self_hosted_model():
    """Finding (docs/security.md): detect_personal_data() does not flag a plain name, so it reaches the
    Apertus prompt (self-hosted, nothing stored). C-PII still keeps the caller's name out of the answer.
    A turn with an e-mail address is removed (edge cases of 5 Dec)."""
    kept = recent_history([{"role": "user", "content": f"Ich bin {NAME}"}])
    assert NAME in kept[0]["content"]
    assert recent_history([{"role": "user", "content": f"Mail {EMAIL}"}])[0]["content"] == "[removed: personal data]"
