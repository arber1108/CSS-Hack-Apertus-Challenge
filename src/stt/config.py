"""STT settings, read once from environment variables and the git-ignored .env file
(see .env.example). Real environment variables win over .env.

| Variable | Default | Meaning |
|---|---|---|
| STT_BACKEND | auto | auto, mlx or faster-whisper. auto = mlx on Apple Silicon, else faster-whisper |
| STT_MODEL | per backend | Hugging Face repo id or local path of the weights |
| STT_DEVICE | auto | faster-whisper only: auto, cpu or cuda |
| STT_COMPUTE_TYPE | auto | faster-whisper only: auto = int8 on CPU, float16 on CUDA |
| STT_CPU_THREADS | 0 | faster-whisper on CPU only: 0 = all cores but two (CTranslate2's own default is 4) |
| STT_LANGUAGE | (auto-detect) | force a language code, e.g. de |
| STT_MIN_CONFIDENCE | 0.5 | below this, needs_repeat is set |
| STT_CONFIRM_CONFIDENCE | 0.75 | below this (but not below STT_MIN_CONFIDENCE), needs_confirmation is set: the widget asks the caller to check the transcript first (CSS-161) |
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


def default_cpu_threads() -> int:
    """All cores this process may use, minus two for the web server, the search model and the voice.
    CTranslate2 uses only 4 threads by default, which leaves most of a laptop idle."""
    try:
        cores = len(os.sched_getaffinity(0))  # cores this process is pinned to (Linux)
    except AttributeError:  # Windows, macOS
        cores = os.cpu_count() or 4
    return max(4, cores - 2)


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
    cpu_threads: int = 0  # 0 = default_cpu_threads()
    confirm_confidence: float = 0.75  # CSS-161: below this, the caller confirms the transcript
    partial: bool = False  # CSS-171: provisional text while recording (POST /api/stt/partial), STT_PARTIAL=1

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
            cpu_threads=int(env("STT_CPU_THREADS", "0")),
            confirm_confidence=float(env("STT_CONFIRM_CONFIDENCE", "0.75")),
            partial=env("STT_PARTIAL", "0") == "1",
        )
