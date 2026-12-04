"""Text to speech (CSS-70): reads the checked answer aloud with Qwen3-TTS (open weights, self-hosted)."""

from .config import TtsSettings
from .normalize import normalize, split_sentences
from .service import TtsService

__all__ = ["TtsService", "TtsSettings", "normalize", "split_sentences"]
