"""TTS settings (CSS-70), read once from environment variables and the git-ignored .env file.

| Variable | Default | Meaning |
|---|---|---|
| TTS_ENABLED | 1 | 0 = no voice; the widget then shows text only |
| TTS_BACKEND | auto | auto, mlx or transformers. auto = mlx on Apple Silicon, else transformers (PyTorch) |
| TTS_MODEL | per backend | Hugging Face repo id or local path of the weights |
| TTS_DEVICE | auto | transformers only: auto, cpu or cuda |
| TTS_VOICE_DE / _FR / _IT / _EN | serena | preset speaker of the CustomVoice model (female: vivian, serena; male: ryan, aiden, eric, dylan) |
| TTS_MAX_CHARS | 3000 | longer texts are rejected |
| TTS_TEMPERATURE | 0.3 | sampling temperature; the model default 0.9 makes each play sound like another voice |
| TTS_SEED | 42 | fixed seed per sentence, so the same text always sounds the same; empty = random |
| TTS_SPEED | 1.15 | speaking tempo, 1.0 = model pace; pitch stays the same (WSOLA time stretch, src/tts/stretch.py) |
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

from src.stt.config import _is_apple_silicon

# Same model (Qwen3-TTS 0.6B CustomVoice, Apache-2.0) in two formats, pinned. See arc42 8.6.
MLX_MODEL = "mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-bf16"
MLX_REVISION = "6415d95f88be018ff9e46813119dc3bc12261328"
TORCH_MODEL = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
TORCH_REVISION = "85e237c12c027371202489a0ec509ded67b5e4b5"

# Serena: warm and calm, picked by Samuel (4 Dec) for all languages; English too (CSS-77, native in Qwen3-TTS).
DEFAULT_VOICE = "serena"


@dataclass(frozen=True)
class TtsSettings:
    enabled: bool
    backend: str
    model: str
    revision: str | None
    device: str
    voices: dict[str, str]
    max_chars: int
    temperature: float = 0.3
    seed: int | None = 42
    speed: float = 1.15

    @classmethod
    def from_env(cls) -> TtsSettings:
        load_dotenv(override=False)
        env = os.environ.get
        backend = env("TTS_BACKEND", "auto").lower()
        if backend == "auto":
            backend = "mlx" if _is_apple_silicon() else "transformers"
        if backend not in {"mlx", "transformers"}:
            raise ValueError(f"TTS_BACKEND must be auto, mlx or transformers, not {backend!r}")
        default_model, default_rev = (MLX_MODEL, MLX_REVISION) if backend == "mlx" else (TORCH_MODEL, TORCH_REVISION)
        model = env("TTS_MODEL") or default_model
        return cls(
            enabled=env("TTS_ENABLED", "1").lower() not in {"0", "false", "no", "off"},
            backend=backend,
            model=os.path.expanduser(model),
            revision=default_rev if model == default_model else None,
            device=env("TTS_DEVICE", "auto"),
            voices={lang: env(f"TTS_VOICE_{lang.upper()}", DEFAULT_VOICE).lower() for lang in ("de", "fr", "it", "en")},
            max_chars=int(env("TTS_MAX_CHARS", "3000")),
            temperature=float(env("TTS_TEMPERATURE", "0.3")),
            seed=int(env("TTS_SEED", "42")) if env("TTS_SEED", "42").strip() else None,
            speed=float(env("TTS_SPEED", "1.15")),
        )
