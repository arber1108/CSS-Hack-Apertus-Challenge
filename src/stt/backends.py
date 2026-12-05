"""Model runtimes. Both run the same weights (gcoli/whisper-large-v3-swiss-german-mit, MIT):

- MlxBackend: Apple Silicon, 8-bit MLX build (what CSS-9 measured).
- FasterWhisperBackend: Linux / Docker / any CPU or CUDA GPU, CTranslate2 copy from the
  model repo's ct2/ folder.

Weights are fetched once (Docker: at build time) and then read from the local cache.
"""

from __future__ import annotations

import math
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .config import SAMPLE_RATE, Settings, default_cpu_threads


@dataclass(frozen=True)
class Transcription:
    text: str
    language: str
    confidence: float  # 0..1, from token log-probs and no-speech probability


# Whisper's language detector often labels Swiss German as Yiddish, Catalan, Dutch or
# Luxembourgish. The bot only supports these, so detection is restricted to them.
# English since CSS-77 (the model is fine-tuned from Whisper large-v3, which knows English).
SUPPORTED_LANGUAGES = ("de", "fr", "it", "en")


def pick_language(probs: dict[str, float]) -> str:
    return max(SUPPORTED_LANGUAGES, key=lambda code: probs.get(code, 0.0))


class Backend(Protocol):
    name: str
    info: dict[str, str]

    def transcribe(self, audio: np.ndarray, language: str | None) -> Transcription: ...


# Whisper can loop on repetitive or unclear audio ("test, test, ..." 200 times for 3.7 s of speech)
# and on a CPU every extra token costs about a tenth of a second. Fast speech is about 3 words or
# 8 tokens per second, so this cap never cuts real speech and stops a loop after a few seconds.
TOKENS_PER_SECOND = 10
MIN_NEW_TOKENS = 24
MAX_NEW_TOKENS = 400  # prompt + new tokens must stay below Whisper's 448


def max_new_tokens(duration_s: float) -> int:
    """Token budget per 30 s window, from the length of the audio."""
    window = min(duration_s, 30.0)
    return max(MIN_NEW_TOKENS, min(MAX_NEW_TOKENS, round(window * TOKENS_PER_SECOND) + MIN_NEW_TOKENS))


def _confidence(segments: list[tuple[float, float, int]]) -> float:
    """segments: (avg_logprob, no_speech_prob, n_tokens). Token-weighted mean, mapped to 0..1."""
    n = sum(max(t, 1) for _, _, t in segments)
    if not segments or n == 0:
        return 0.0
    logprob = sum(lp * max(t, 1) for lp, _, t in segments) / n
    no_speech = sum(ns * max(t, 1) for _, ns, t in segments) / n
    return round(max(0.0, min(1.0, math.exp(logprob) * (1.0 - no_speech))), 3)


class MlxBackend:
    def __init__(self, settings: Settings) -> None:
        import mlx_whisper  # only installed on Apple Silicon

        self._mlx = mlx_whisper
        self.model = settings.model
        self.name = f"{Path(settings.model).name} (mlx)"
        self.info = {"model": settings.model, "backend": "mlx-whisper", "device": "Apple GPU (Metal)"}
        self._lock = threading.Lock()

    def _detect_language(self, audio: np.ndarray) -> str:
        import mlx.core as mx
        from mlx_whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim
        from mlx_whisper.decoding import detect_language
        from mlx_whisper.transcribe import ModelHolder

        model = ModelHolder.get_model(self.model, mx.float16)  # same instance transcribe() uses
        mel = log_mel_spectrogram(audio, n_mels=model.dims.n_mels, padding=N_SAMPLES)
        _, probs = detect_language(model, pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16))
        return pick_language(probs[0] if isinstance(probs, list) else probs)

    def transcribe(self, audio: np.ndarray, language: str | None) -> Transcription:
        with self._lock:  # one inference at a time on the GPU
            language = language or self._detect_language(audio)
            r = self._mlx.transcribe(
                audio, path_or_hf_repo=self.model, language=language, temperature=0.0,
                condition_on_previous_text=False, verbose=None,
            )
        segs = [(s["avg_logprob"], s["no_speech_prob"], len(s["tokens"])) for s in r["segments"]]
        return Transcription(r["text"].strip(), r.get("language") or language or "", _confidence(segs))


class FasterWhisperBackend:
    def __init__(self, settings: Settings) -> None:
        from faster_whisper import WhisperModel

        path = resolve_ct2_path(settings.model)
        device = settings.device
        if device == "auto":
            import ctranslate2

            device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        compute = settings.compute_type
        if compute == "auto":
            compute = "float16" if device == "cuda" else "int8"
        threads = settings.cpu_threads or default_cpu_threads()
        self._model = WhisperModel(str(path), device=device, compute_type=compute, cpu_threads=threads)
        self.name = f"{Path(settings.model).name} (faster-whisper, {device}, {compute})"
        where = f"{device}, {compute}" + (f", {threads} threads" if device == "cpu" else "")
        self.info = {"model": settings.model, "backend": "faster-whisper (CTranslate2)", "device": where}
        self._lock = threading.Lock()

    def transcribe(self, audio: np.ndarray, language: str | None) -> Transcription:
        with self._lock:
            first = None
            if language is None:
                language, first = self._detect_language(audio)
            with _reuse_first_encoding(self._model, first):
                segments, info = self._model.transcribe(
                    audio, language=language, beam_size=1, temperature=0.0,
                    condition_on_previous_text=False, vad_filter=False,
                    max_new_tokens=max_new_tokens(len(audio) / SAMPLE_RATE),
                )
                segments = list(segments)
        segs = [(s.avg_logprob, s.no_speech_prob, len(s.tokens)) for s in segments]
        text = " ".join(s.text.strip() for s in segments).strip()
        return Transcription(text, info.language or language or "", _confidence(segs))

    def _detect_language(self, audio: np.ndarray):
        """Language of the first 30 s window, plus that window's encoder output. The encoder is
        most of the work on a CPU (large-v3: several seconds per window), so transcribe() reuses it
        instead of running it a second time (faster-whisper's own detect_language would not)."""
        from faster_whisper.audio import pad_or_trim

        model = self._model
        features = model.feature_extractor(audio)
        # Same first window as faster-whisper's transcribe loop (generate_segments).
        size = min(model.feature_extractor.nb_max_frames, features.shape[-1] - 1)
        encoded = model.encode(pad_or_trim(features[:, :size]))
        probs = {token[2:-2]: p for token, p in model.model.detect_language(encoded)[0]}
        return pick_language(probs), encoded


@contextmanager
def _reuse_first_encoding(model, encoded):
    """While active, the model's next encode() call returns `encoded` instead of computing it.
    Callers hold the backend lock, so no other request can see the swap."""
    if encoded is None:
        yield
        return
    original = model.encode
    pending = [encoded]

    def encode(features):
        return pending.pop() if pending else original(features)

    model.encode = encode
    try:
        yield
    finally:
        del model.encode  # back to the class method


def resolve_ct2_path(model: str) -> Path:
    """Local folder with CTranslate2 weights. Accepts a local path or a Hugging Face repo id
    whose ct2/ folder holds the converted model."""
    local = Path(model)
    if local.exists():
        return local / "ct2" if (local / "ct2" / "model.bin").exists() else local
    from huggingface_hub import snapshot_download

    root = Path(snapshot_download(model, allow_patterns=["ct2/*"]))
    return root / "ct2"


def load_backend(settings: Settings) -> Backend:
    if settings.backend == "mlx":
        return MlxBackend(settings)
    return FasterWhisperBackend(settings)
