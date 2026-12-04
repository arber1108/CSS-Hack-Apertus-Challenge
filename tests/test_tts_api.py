"""POST /api/tts with a fake TTS model (CSS-70): no download, no GPU."""

from __future__ import annotations

import io
import time
import wave

import anyio
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.tts.config import TtsSettings
from src.tts.service import TtsService


class FakeTts:
    name = "fake-tts"
    info = {"model": "fake-tts", "backend": "fake", "device": "none"}
    sample_rate = 24_000

    def __init__(self, fail: bool = False, delay: float = 0.0) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.fail, self.delay = fail, delay

    def stream(self, text, lang, voice):
        self.calls.append((text, lang, voice))
        if self.fail:
            raise RuntimeError("model crashed")
        for _ in range(2):  # two chunks per sentence, like a streaming model
            time.sleep(self.delay)
            yield np.full(1200, 0.25, dtype=np.float32)


def settings(**over) -> TtsSettings:
    base = dict(enabled=True, backend="mlx", model="fake", revision=None, device="auto",
                voices={"de": "vivian", "fr": "serena", "it": "ryan"}, max_chars=3000, speed=1.0)
    return TtsSettings(**{**base, **over})


@pytest.fixture
def client():
    def make(backend=None, **over):
        app.state.tts = TtsService(backend or FakeTts(), settings(**over)) if backend is not False else None
        return TestClient(app)

    yield make
    app.state.tts = None


def test_streams_a_wav_with_numbers_as_words(client):
    fake = FakeTts()
    r = client(fake).post("/api/tts", json={"text": "Sie zahlen CHF 370. Die Versicherung übernimmt CHF 630.", "lang": "de"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"
    assert r.headers["cache-control"] == "no-store"
    assert r.content[:4] == b"RIFF" and r.content[8:12] == b"WAVE"
    # header + per sentence 2 chunks x 1200 samples x 2 bytes
    assert len(r.content) == 44 + len(fake.calls) * 2 * 1200 * 2
    spoken = " ".join(text for text, _, _ in fake.calls)
    assert "dreihundertsiebzig Franken" in spoken and "sechshundertdreissig Franken" in spoken
    assert not any(ch.isdigit() for ch in spoken)
    assert {lang for _, lang, _ in fake.calls} == {"de"}


def test_answer_language_wins_and_picks_the_voice(client):
    fake = FakeTts()
    r = client(fake).post("/api/tts", json={"text": "Vous payez d'abord la franchise, puis la quote-part de 10 %.", "lang": "de"})
    assert r.status_code == 200
    assert r.headers["x-language"] == "fr"
    assert fake.calls[0][1:] == ("fr", "serena")
    assert "dix pour cent" in fake.calls[0][0]


def test_dialect_hint_is_read_in_standard_german(client):
    fake = FakeTts()
    client(fake).post("/api/tts", json={"text": "Grüezi", "lang": "gsw"})
    assert fake.calls[0][1] == "de"


def test_wav_is_playable(client):
    r = client().post("/api/tts", json={"text": "Ihre Franchise beträgt CHF 300.", "lang": "de"})
    # The streamed header has an unknown length; patch it like a player would and read the samples.
    data = r.content[44:]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(24_000), w.writeframes(data)
    with wave.open(io.BytesIO(buf.getvalue())) as w:
        assert w.getnframes() == 2400 and w.getframerate() == 24_000


def test_no_tts_means_503_and_the_chat_keeps_working(client):
    r = client(False).post("/api/tts", json={"text": "Hallo", "lang": "de"})
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "tts_unavailable"


def test_nothing_speakable(client):
    r = client().post("/api/tts", json={"text": "https://www.bag.admin.ch", "lang": "de"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "nothing_to_say"


def test_too_long(client):
    r = client(max_chars=10).post("/api/tts", json={"text": "Das ist ein langer Text.", "lang": "de"})
    assert r.status_code == 413


def test_model_error_ends_the_stream_without_leaking_text(client, caplog):
    r = client(FakeTts(fail=True)).post("/api/tts", json={"text": "Meine Versichertennummer ist geheim.", "lang": "de"})
    assert r.status_code == 200 and len(r.content) == 44  # header only
    assert "Versichertennummer" not in caplog.text


def test_health_shows_the_tts_model(client):
    assert client().get("/health").json()["tts"] == FakeTts.info


def test_stops_when_the_consumer_goes_away():
    fake = FakeTts(delay=0.01)
    service = TtsService(fake, settings())
    stream = service.stream([f"Satz Nummer {i}." for i in range(50)], "de")
    next(stream)
    stream.close()  # client disconnected
    time.sleep(0.2)
    assert len(fake.calls) < 5


def test_synthesize_wav_has_a_real_length():
    wav_bytes = TtsService(FakeTts(), settings()).synthesize_wav("Ihre Franchise beträgt CHF 300.", "de")
    with wave.open(io.BytesIO(wav_bytes)) as w:
        assert w.getnframes() == 2400


def test_cancel_frees_the_worker_for_the_next_request():
    """Stop, then play again (Samuel, 4 Dec): the second request must not wait for the first answer."""
    fake = FakeTts(delay=0.05)
    service = TtsService(fake, settings())
    first = service.start([f"Satz Nummer {i}." for i in range(40)], "de")
    assert first.next_chunk() is not None
    first.cancel()
    started = time.perf_counter()
    second = service.start(["Neuer Satz."], "de")
    assert second.next_chunk() is not None
    assert time.perf_counter() - started < 0.5  # not 40 sentences x 2 chunks x 50 ms


def test_cancel_wakes_a_waiting_reader():
    fake = FakeTts(delay=0.3)
    service = TtsService(fake, settings())
    synthesis = service.start(["Ein Satz."], "de")
    import threading
    threading.Timer(0.05, synthesis.cancel).start()
    started = time.perf_counter()
    assert synthesis.next_chunk() is None
    assert time.perf_counter() - started < 0.3


def test_speed_makes_the_audio_shorter():
    normal = TtsService(FakeTts(), settings(speed=1.0)).synthesize_wav("Ihre Franchise beträgt CHF 300.", "de")
    fast = TtsService(FakeTts(), settings(speed=1.2)).synthesize_wav("Ihre Franchise beträgt CHF 300.", "de")
    assert (len(normal) - 44) / 2 == 2400
    assert (len(fast) - 44) / 2 == round(2400 / 1.2)


def test_disconnect_stops_synthesis_without_waiting_for_the_current_chunk():
    """Barge-in (CSS-64): the user presses the mic while the answer is read aloud. The browser
    drops the request; the endpoint must stop synthesis at once, not after the sentence the
    model is making right now (which can take seconds on a real model)."""
    from unittest.mock import MagicMock

    from src.api.main import TtsRequest, text_to_speech

    fake = FakeTts(delay=1.0)  # one slow chunk, like a long sentence on a real model
    request = MagicMock()
    request.app.state.tts = TtsService(fake, settings())
    response = text_to_speech(TtsRequest(text="Ein langer Satz.", lang="de"), request)

    async def run() -> float:
        body = response.body_iterator
        assert (await anext(body))[:4] == b"RIFF"
        async with anyio.create_task_group() as tg:  # how Starlette streams and listens for disconnect
            tg.start_soon(anext, body)  # waits for the slow first chunk
            await anyio.sleep(0.05)
            started = time.perf_counter()
            tg.cancel_scope.cancel()  # the client disconnected
        return time.perf_counter() - started

    assert anyio.run(run) < 0.3
