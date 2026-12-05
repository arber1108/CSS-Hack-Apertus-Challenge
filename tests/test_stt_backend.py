"""FasterWhisperBackend without real weights: the encoder runs once per request, also with
language detection, and the CPU thread count reaches CTranslate2."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from src.stt import backends
from src.stt.backends import FasterWhisperBackend
from src.stt.config import default_cpu_threads


class FakeWhisper:
    """Mimics faster-whisper: transcribe() encodes its first window through self.encode."""

    def __init__(self, probs: list[tuple[str, float]]) -> None:
        self.encoded = 0
        self.languages: list[str] = []
        self.feature_extractor = lambda audio: np.zeros((128, 1001), dtype=np.float32)
        self.feature_extractor.nb_max_frames = 3000  # type: ignore[attr-defined]
        self.model = SimpleNamespace(detect_language=lambda enc: [probs])

    def encode(self, features):
        self.encoded += 1
        return f"encoding-{self.encoded}"

    def transcribe(self, audio, language, **kwargs):
        self.languages.append(language)
        enc = self.encode(audio)
        seg = SimpleNamespace(text=f" {enc} ", avg_logprob=-0.1, no_speech_prob=0.0, tokens=[1, 2])
        return iter([seg]), SimpleNamespace(language=language)


def backend(probs):
    b = FasterWhisperBackend.__new__(FasterWhisperBackend)
    b._model = FakeWhisper(probs)
    b._lock = backends.threading.Lock()
    return b


def test_detection_reuses_the_encoder_output():
    b = backend([("<|yi|>", 0.5), ("<|de|>", 0.3), ("<|fr|>", 0.2)])
    r = b.transcribe(np.zeros(16_000, dtype=np.float32), None)
    assert b._model.encoded == 1  # one encoder pass, not two
    assert r.text == "encoding-1"  # the detection's encoding fed the transcription
    assert r.language == "de"  # Yiddish is not supported, the best supported language wins
    assert "encode" not in vars(b._model)  # swap undone
    b.transcribe(np.zeros(16_000, dtype=np.float32), None)
    assert b._model.encoded == 2


def test_forced_language_skips_detection():
    b = backend([("<|fr|>", 0.9)])
    r = b.transcribe(np.zeros(16_000, dtype=np.float32), "de")
    assert b._model.encoded == 1 and r.language == "de"


def test_default_cpu_threads_uses_more_than_ctranslate2_default():
    assert default_cpu_threads() >= 4


def test_token_budget_follows_the_audio_length():
    from src.stt.backends import MAX_NEW_TOKENS, max_new_tokens

    assert max_new_tokens(3.66) < 70  # the 3.7 s "test" loop produced ~400 tokens
    assert max_new_tokens(0.5) >= 24
    assert max_new_tokens(30) == max_new_tokens(55) <= MAX_NEW_TOKENS
    # fast speech, ~3 words (~8 tokens) per second, always fits
    assert all(max_new_tokens(s) >= 8 * s for s in (1, 5, 10, 30))


def test_transcribe_passes_the_token_budget():
    b = backend([("<|de|>", 0.9)])
    seen = {}
    orig = b._model.transcribe

    def spy(audio, language, **kwargs):
        seen.update(kwargs)
        return orig(audio, language, **kwargs)

    b._model.transcribe = spy
    b.transcribe(np.zeros(16_000 * 4, dtype=np.float32), "de")
    assert seen["max_new_tokens"] == 64
