from __future__ import annotations

import io
import wave

import numpy as np
import pytest

from src.stt.backends import Transcription
from src.stt.config import Settings


def wav_bytes(seconds: float, amplitude: float = 0.2, rate: int = 44_100) -> bytes:
    """A mono 16-bit WAV with a tone (amplitude > 0) or silence (amplitude 0)."""
    t = np.arange(int(seconds * rate)) / rate
    pcm = (amplitude * np.sin(2 * np.pi * 220 * t) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class FakeBackend:
    name = "fake"
    info = {"model": "fake", "backend": "fake", "device": "none"}

    def __init__(self, text: str = "Meine Franchise ist dreihundert Franken.", confidence: float = 0.8,
                 language: str = "de") -> None:
        self.text, self.confidence, self.language = text, confidence, language
        self.calls: list[np.ndarray] = []

    def transcribe(self, audio: np.ndarray, language: str | None) -> Transcription:
        self.calls.append(audio)
        return Transcription(self.text, self.language, self.confidence)


@pytest.fixture
def settings() -> Settings:
    return Settings(backend="mlx", model="fake", device="cpu", compute_type="int8", language=None,
                    min_confidence=0.5, min_speech_s=0.5, max_audio_s=60, max_upload_mb=1)


@pytest.fixture(autouse=True)
def _retrieval_off_by_default(monkeypatch):
    """Retrieval is on by default (CSS-53), but tests must not load bge-m3 or a local index; tests that need it set RETRIEVAL."""
    monkeypatch.setenv("RETRIEVAL", "off")
