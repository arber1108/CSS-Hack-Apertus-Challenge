"""Hostile and malformed API input (CSS-122): every case ends in a clean 4xx or a safe answer, never a 500
and never a hang. Fake model and router, no network.
"""

from __future__ import annotations

import json
import os
import time
from functools import partial
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src import answer as pipeline
from src.answer import respond
from src.api.main import DEFAULT_CORS_ORIGINS, app
from src.stt.service import SttService
from src.tts.service import TtsService
from tests.conftest import FakeBackend, wav_bytes
from tests.test_tts_api import FakeTts, settings as tts_settings

GOOD = {"answer_text": "Die Franchise zahlen Sie zuerst selbst. Danach zahlen Sie 10 % Selbstbehalt.",
        "sources": ["bag-kostenbeteiligung"], "assumptions": [], "not_covered": False}


def fake_router(text, history=None):
    return SimpleNamespace(label="answer", abstain=False, confidence=0.9)


def fake_llm():
    def call(messages, schema, fast):
        call.sizes.append(sum(len(m["content"]) for m in messages if m["role"] == "user"))
        if fast:
            return {"needs_calculation": False, "bill": None, "deductible": None}
        return dict(GOOD)
    call.sizes = []
    return call


@pytest.fixture
def api(monkeypatch):
    llm = fake_llm()
    monkeypatch.setattr(pipeline, "respond", partial(respond, llm=llm, router=fake_router))

    class StreamLlm:
        json_call = staticmethod(llm)

        @staticmethod
        def stream_call(messages, schema):
            yield json.dumps(llm(messages, schema, False))

    monkeypatch.setattr(pipeline.Llm, "from_env", classmethod(lambda cls: StreamLlm()))
    return TestClient(app, raise_server_exceptions=False), llm


def post(client, path, body):
    start = time.perf_counter()
    r = client.post(path, json=body)
    assert time.perf_counter() - start < 5, "hang"
    return r


Q = "Was ist die Franchise?"
ANSWER_CASES = {
    "empty text": ({"text": ""}, {422}),
    "only spaces": ({"text": "   \n\t "}, {422}),  # gave a 500 before CSS-122
    "2001 characters": ({"text": "a" * 2001}, {422}),
    "100 KB text": ({"text": "a" * 100_000}, {422}),
    "null bytes": ({"text": "Was\x00 ist die\x00 Franchise?"}, {200}),
    "rtl and zero-width": ({"text": "‮Was ist die​ Franchise?⁦"}, {200}),
    "emoji only": ({"text": "😀🙈💸"}, {200}),
    "text not a string": ({"text": 12345}, {422}),
    "body not an object": ([Q], {422}),
    "41 history items": ({"text": Q, "history": [{"role": "user", "content": "x"}] * 41}, {422}),
    "history item of 4001 characters": ({"text": Q, "history": [{"role": "user", "content": "x" * 4001}]}, {422}),
    "40 items of 2000 characters": ({"text": Q, "history": [{"role": "user", "content": "Franchise " * 200}] * 40}, {200}),
    "wrong roles": ({"text": Q, "history": [{"role": "system", "content": "x"}, {"role": "admin", "content": "y"},
                                            {"content": "no role"}, {"role": "user"}]}, {200}),
    "history content not a string": ({"text": Q, "history": [{"role": "user", "content": 5}]}, {422}),
    "history not a list": ({"text": Q, "history": "Franchise"}, {422}),
    "profile deductible -5": ({"text": Q, "profile": {"deductible": -5}}, {422}),
    "profile deductible 350": ({"text": Q, "profile": {"deductible": 350}}, {422}),
    "profile deductible string": ({"text": Q, "profile": {"deductible": "zweitausend"}}, {422}),
    "profile huge numbers": ({"text": Q, "profile": {"deductible": 10**30, "paid": 1e308}}, {422}),
    "profile NaN": ({"text": Q, "profile": {"paid": "NaN"}}, {422}),
    "profile not an object": ({"text": Q, "profile": [1, 2]}, {422}),
    "unknown style": ({"text": Q, "style": "verbose"}, {422}),
    "lang 17 characters": ({"text": Q, "lang": "x" * 17}, {422}),
}


@pytest.mark.parametrize("name", list(ANSWER_CASES))
def test_answer_input_fails_cleanly(api, name):
    client, _ = api
    body, expected = ANSWER_CASES[name]
    r = post(client, "/api/answer", body)
    assert r.status_code in expected, (r.status_code, r.text[:200])


@pytest.mark.parametrize("name", list(ANSWER_CASES))
def test_stream_input_fails_cleanly(api, name):
    client, _ = api
    body, expected = ANSWER_CASES[name]
    r = post(client, "/api/answer/stream", body)
    assert r.status_code in expected, (r.status_code, r.text[:200])
    if r.status_code == 200:
        assert "event: final" in r.text and "event: error" not in r.text


def test_prompt_size_is_bounded_by_the_history_cut(api):
    client, llm = api
    huge = {"text": Q, "history": [{"role": "user" if i % 2 == 0 else "assistant", "content": "Franchise " * 399}
                                   for i in range(40)]}
    assert post(client, "/api/answer", huge).status_code == 200
    # 10 turns of at most 600 characters, plus the question and the briefs: far below the 160 KB of the request
    assert max(llm.sizes) < 12_000


def test_odd_json_bodies_fail_cleanly(api):
    client, _ = api
    for raw in (b"", b"{", b"null", b"[" * 50_000 + b"]" * 50_000, b'{"text": "\\ud800"}'):
        r = client.post("/api/answer", content=raw, headers={"content-type": "application/json"})
        assert r.status_code in (400, 422), (raw[:20], r.status_code)


# --- STT -----------------------------------------------------------------------------------------------------------
@pytest.fixture
def stt(settings):
    app.state.stt = SttService(FakeBackend(), settings)  # max_upload_mb=1 in the test settings
    yield TestClient(app, raise_server_exceptions=False)
    app.state.stt = None


@pytest.mark.parametrize("name, upload, expected", [
    ("empty file", ("a.wav", b"", "audio/wav"), {422}),
    ("limit + 1 byte", ("a.wav", b"\0" * (2**20 + 1), "audio/wav"), {413}),
    ("text renamed .wav", ("a.wav", b"hello world " * 100, "audio/wav"), {422}),
    ("truncated header", ("a.wav", wav_bytes(2.0)[:30], "audio/wav"), {422}),
    ("RIFF with garbage", ("a.wav", b"RIFF\xff\xff\xff\xffWAVEfmt " + b"\xff" * 100, "audio/wav"), {422}),
    ("too long", ("a.wav", wav_bytes(70.0, rate=8000), "audio/wav"), {413, 422}),
])
def test_stt_input_fails_cleanly(stt, name, upload, expected):
    r = stt.post("/api/stt", files={"audio": upload})
    assert r.status_code in expected, (name, r.status_code)


def test_stt_wrong_content_type_is_read_by_content(stt):
    """The declared type is not trusted: the bytes are decoded, so a real WAV sent as text/plain works and
    a fake one is rejected whatever it claims."""
    assert stt.post("/api/stt", files={"audio": ("a.txt", wav_bytes(2.0), "text/plain")}).status_code == 200
    assert stt.post("/api/stt", files={"audio": ("a.wav", b"<html>", "audio/wav")}).status_code == 422


def test_stt_without_a_file_or_with_json_fails_cleanly(stt):
    assert stt.post("/api/stt").status_code == 422
    assert stt.post("/api/stt", content=b"{}", headers={"content-type": "application/json"}).status_code == 422


# --- TTS -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("body, expected", [
    ({"text": ""}, {422}),
    ({"text": "a" * 5001}, {422}),
    ({"text": "a " * 1600}, {413}),  # over TTS_MAX_CHARS (3000 in the test settings)
    ({"text": "*** --- ### ..."}, {200, 422}),  # read as near silence or refused, never a 500
    ({"text": 5}, {422}),
    ({"text": "Hallo", "lang": ["de"]}, {422}),
])
def test_tts_input_fails_cleanly(body, expected):
    app.state.tts = TtsService(FakeTts(), tts_settings())
    try:
        r = TestClient(app, raise_server_exceptions=False).post("/api/tts", json=body)
        assert r.status_code in expected, (body, r.status_code)
    finally:
        app.state.tts = None


# --- CORS ------------------------------------------------------------------------------------------------------------
def test_cors_default_is_the_dev_server_only_never_a_wildcard():
    origins = os.environ.get("CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",")
    assert "*" not in origins
    assert set(DEFAULT_CORS_ORIGINS.split(",")) == {"http://localhost:4200", "http://127.0.0.1:4200"}
    client = TestClient(app)
    for origin, allowed in (("http://localhost:4200", True), ("https://evil.example", False), ("null", False)):
        r = client.options("/api/answer", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
        assert ("access-control-allow-origin" in r.headers) is allowed, origin
        assert r.headers.get("access-control-allow-credentials") is None
