"""STT settings, read once from environment variables and the git-ignored .env file
(see .env.example). Real environment variables win over .env.

| Variable | Default | Meaning |
|---|---|---|
| STT_BACKEND | auto | auto, mlx or faster-whisper. auto = mlx on Apple Silicon, else faster-whisper |
| STT_MODEL | per backend | Hugging Face repo id or local path of the weights |
| STT_DEVICE | auto | faster-whisper only: auto, cpu or cuda |
| STT_COMPUTE_TYPE | auto | faster-whisper only: auto = int8 on CPU, float16 on CUDA |
| STT_LANGUAGE | (auto-detect) | force a language code, e.g. de |
| STT_MIN_CONFIDENCE | 0.5 | below this, needs_repeat is set |
| STT_MIN_SPEECH_S | 0.5 | less voiced audio than this is rejected |
| STT_MAX_AUDIO_S | 60 | longer audio is cut |
| STT_MAX_UPLOAD_MB | 10 | larger uploads are rejected |
"""

from __future__ import annotations

import os
import platform
import sys
from dataclasses import dataclass

from dotenv import load_dotenv

# Same weights (gcoli/whisper-large-v3-swiss-german-mit, MIT) in two formats. See arc42 8.6.
MLX_MODEL = "gcoli/whisper-large-v3-swiss-german-mit-mlx-q8"
CT2_MODEL = "gcoli/whisper-large-v3-swiss-german-mit"  # CTranslate2 copy lives in its ct2/ folder

SAMPLE_RATE = 16_000


def _is_apple_silicon() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64"


@dataclass(frozen=True)
class Settings:
    backend: str
    model: str
    device: str
    compute_type: str
    language: str | None
    min_confidence: float
    min_speech_s: float
    max_audio_s: float
    max_upload_mb: float

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv(override=False)
        env = os.environ.get
        backend = env("STT_BACKEND", "auto").lower()
        if backend == "auto":
            backend = "mlx" if _is_apple_silicon() else "faster-whisper"
        if backend not in {"mlx", "faster-whisper"}:
            raise ValueError(f"STT_BACKEND must be auto, mlx or faster-whisper, not {backend!r}")
        default_model = MLX_MODEL if backend == "mlx" else CT2_MODEL
        return cls(
            backend=backend,
            model=os.path.expanduser(env("STT_MODEL", default_model)),
            device=env("STT_DEVICE", "auto"),
            compute_type=env("STT_COMPUTE_TYPE", "auto"),
            language=env("STT_LANGUAGE") or None,
            min_confidence=float(env("STT_MIN_CONFIDENCE", "0.5")),
            min_speech_s=float(env("STT_MIN_SPEECH_S", "0.5")),
            max_audio_s=float(env("STT_MAX_AUDIO_S", "60")),
            max_upload_mb=float(env("STT_MAX_UPLOAD_MB", "10")),
        )
