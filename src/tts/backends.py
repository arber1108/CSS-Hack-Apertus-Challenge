"""TTS runtimes (CSS-70). Both run Qwen3-TTS 0.6B CustomVoice (Apache-2.0):

- MlxBackend: Apple Silicon via mlx-audio, streams audio chunks while it generates (the live demo).
- TorchBackend: Linux / Docker, the official `qwen-tts` package on PyTorch (CUDA if present,
  else CPU: slow but working). Returns one chunk per sentence.

Weights are fetched once from a pinned revision (Docker: at build time) and then read locally.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

import numpy as np

from .config import TtsSettings

# Language names the model expects.
MODEL_LANGUAGE = {"de": "german", "fr": "french", "it": "italian", "en": "english"}
SAMPLE_RATE = 24_000


class TtsBackend(Protocol):
    name: str
    info: dict[str, str]
    sample_rate: int

    def stream(self, text: str, lang: str, voice: str) -> Iterator[np.ndarray]:
        """Mono float32 audio in [-1, 1], in one or more chunks."""
        ...


def local_weights(settings: TtsSettings) -> str:
    """A local folder with the weights: the given path, or the pinned snapshot of the repo."""
    if Path(settings.model).exists():
        return settings.model
    from huggingface_hub import snapshot_download

    return snapshot_download(settings.model, revision=settings.revision)


class MlxBackend:
    def __init__(self, settings: TtsSettings) -> None:
        from mlx_audio.tts.utils import load_model  # only installed on Apple Silicon

        self._model = load_model(local_weights(settings))
        self._settings = settings
        self.sample_rate = int(getattr(self._model, "sample_rate", SAMPLE_RATE))
        self.name = f"{Path(settings.model).name} (mlx)"
        self.info = {"model": settings.model, "backend": "mlx-audio", "device": "Apple GPU (Metal)"}

    def stream(self, text: str, lang: str, voice: str) -> Iterator[np.ndarray]:
        import mlx.core as mx

        if self._settings.seed is not None:
            mx.random.seed(self._settings.seed)  # same voice on every play (sampling is random otherwise)
        for result in self._model.generate_custom_voice(
            text=text, speaker=voice, language=MODEL_LANGUAGE[lang], stream=True, streaming_interval=0.5,
            temperature=self._settings.temperature,
        ):
            yield np.asarray(result.audio, dtype=np.float32)


class TorchBackend:
    def __init__(self, settings: TtsSettings) -> None:
        import torch
        from qwen_tts import Qwen3TTSModel  # Linux only (dependency group "tts")

        device = settings.device
        if device == "auto":
            device = "cuda:0" if torch.cuda.is_available() else "cpu"
        dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32
        self._model = Qwen3TTSModel.from_pretrained(local_weights(settings), device_map=device, dtype=dtype)
        self._settings = settings
        self.sample_rate = SAMPLE_RATE
        self.name = f"{Path(settings.model).name} (transformers, {device})"
        self.info = {"model": settings.model, "backend": "qwen-tts (PyTorch)", "device": f"{device}, {dtype}"}

    def stream(self, text: str, lang: str, voice: str) -> Iterator[np.ndarray]:
        import torch

        if self._settings.seed is not None:
            torch.manual_seed(self._settings.seed)  # same voice on every play
        t = self._settings.temperature
        wavs, sample_rate = self._model.generate_custom_voice(
            text=text, language=MODEL_LANGUAGE[lang], speaker=voice, temperature=t, subtalker_temperature=t)
        self.sample_rate = int(sample_rate)
        yield np.asarray(wavs[0], dtype=np.float32)


def load_backend(settings: TtsSettings) -> TtsBackend:
    if settings.backend == "mlx":
        return MlxBackend(settings)
    return TorchBackend(settings)
