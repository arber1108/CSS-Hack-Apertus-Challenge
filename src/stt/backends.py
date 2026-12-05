"""Model runtimes. Both run the same weights (gcoli/whisper-large-v3-swiss-german-mit, MIT):

- MlxBackend: Apple Silicon, 8-bit MLX build (what CSS-9 measured).
- FasterWhisperBackend: Linux / Docker / any CPU or CUDA GPU, CTranslate2 copy from the
  model repo's ct2/ folder.

Weights are fetched once (Docker: at build time) and then read from the local cache.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .config import Settings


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
        self._model = WhisperModel(str(path), device=device, compute_type=compute)
        self.name = f"{Path(settings.model).name} (faster-whisper, {device}, {compute})"
        self.info = {"model": settings.model, "backend": "faster-whisper (CTranslate2)",
                     "device": f"{device}, {compute}"}
        self._lock = threading.Lock()

    def transcribe(self, audio: np.ndarray, language: str | None) -> Transcription:
        with self._lock:
            if language is None:
                _, _, all_probs = self._model.detect_language(audio)
                language = pick_language(dict(all_probs))
            segments, info = self._model.transcribe(
                audio, language=language, beam_size=1, temperature=0.0,
                condition_on_previous_text=False, vad_filter=False,
            )
            segments = list(segments)
        segs = [(s.avg_logprob, s.no_speech_prob, len(s.tokens)) for s in segments]
        text = " ".join(s.text.strip() for s in segments).strip()
        return Transcription(text, info.language or language or "", _confidence(segs))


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
