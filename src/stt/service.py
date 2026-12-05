"""Speech to text, end to end: bytes in, stage-1 JSON contract out.

Contract: docs/stage-1-speech-to-text.md section 3. The audio only lives in memory for the
duration of the call.
"""

from __future__ import annotations

import re
import time
import uuid
from typing import Literal

import numpy as np
from pydantic import BaseModel

from .amounts import extract_amounts
from .audio import prepare
from .backends import Backend
from .config import SAMPLE_RATE, Settings
from .personal_data import detect_personal_data

Language = Literal["gsw", "de", "fr", "it", "en", "other"]

# Whisper invents subtitle credits on silence, noise or music. Treat them as "not understood".
_HALLUCINATIONS = re.compile(
    r"untertitel|sous-titr|amara\.org|radio-canada|zdf|swr|vielen dank fürs zuschauen"
    r"|merci d'avoir regardé|abonniert|sottotitoli",
    re.IGNORECASE,
)


def looks_hallucinated(text: str) -> bool:
    return bool(_HALLUCINATIONS.search(text))


MAX_REPEATS = 3
_MAX_PHRASE_WORDS = 4


def _norm(word: str) -> str:
    return re.sub(r"[^\w']", "", word.lower())


def collapse_repeats(text: str, max_repeats: int = MAX_REPEATS) -> str:
    """Cut a word or short phrase (up to 4 words) that repeats more than max_repeats times in a
    row down to max_repeats. Whisper loops like this on repetitive or unclear audio; nobody asks
    a health insurance question by saying the same thing four times in a row."""
    words = text.split()
    keys = [_norm(w) for w in words]
    out: list[str] = []
    i = 0
    while i < len(words):
        step = 1
        for n in range(1, _MAX_PHRASE_WORDS + 1):
            phrase = keys[i:i + n]
            if len(phrase) < n or not all(phrase):
                break
            reps = 1
            while keys[i + reps * n:i + (reps + 1) * n] == phrase:
                reps += 1
            if reps > max_repeats:
                out.extend(words[i:i + n * max_repeats])
                step = n * reps
                break
        if step == 1:
            out.append(words[i])
        i += step
    return " ".join(out).rstrip(",;")


class SttResult(BaseModel):
    request_id: str
    language: Language
    transcript_raw: str
    transcript_de: str
    amounts_chf: list[int | float]
    personal_data_detected: bool
    confidence: float
    needs_repeat: bool
    model: str
    duration_s: float
    latency_ms: int


def _language(code: str) -> Language:
    # The model writes Standard German for Swiss German speech and reports "de" for both,
    # so gsw cannot be told apart from de here.
    return code if code in ("de", "fr", "it", "en") else "other"  # type: ignore[return-value]


class SttService:
    def __init__(self, backend: Backend, settings: Settings) -> None:
        self.backend = backend
        self.settings = settings

    def warm_up(self) -> None:
        """Load the weights and compile kernels before the first real request."""
        t = np.linspace(0, 1, SAMPLE_RATE, dtype=np.float32)
        self.backend.transcribe(0.1 * np.sin(2 * np.pi * 220 * t), "de")

    def transcribe(self, data: bytes) -> SttResult:
        t0 = time.perf_counter()
        audio, duration = prepare(data, self.settings.min_speech_s, self.settings.max_audio_s)
        result = self.backend.transcribe(audio, self.settings.language)
        del audio
        text = collapse_repeats(result.text)
        if looks_hallucinated(text):
            text = ""
        needs_repeat = not text or result.confidence < self.settings.min_confidence
        return SttResult(
            request_id=str(uuid.uuid4()),
            language=_language(result.language),
            transcript_raw=text,
            transcript_de=text,  # the model already outputs Standard German (or French, Italian, English)
            amounts_chf=extract_amounts(text),
            personal_data_detected=detect_personal_data(text),
            confidence=result.confidence,
            needs_repeat=needs_repeat,
            model=self.backend.name,
            duration_s=round(duration, 2),
            latency_ms=round((time.perf_counter() - t0) * 1000),
        )
