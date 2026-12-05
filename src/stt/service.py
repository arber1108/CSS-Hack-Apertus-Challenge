"""Speech to text, end to end: bytes in, stage-1 JSON contract out.

Contract: docs/stage-1-speech-to-text.md section 3. The audio only lives in memory for the
duration of the call.
"""

from __future__ import annotations

import re
import threading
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
ConfirmReason = Literal["low_confidence", "amounts"]
AmountRole = Literal["franchise", "bill"]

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
    # CSS-186: what each amount in amounts_chf is ("franchise", "bill" or None when unknown), paired like
    # the calculator pairs them (src/amount_roles.py). The "Stimmt das?" card labels its chips with it.
    amount_roles: list[AmountRole | None] = []
    personal_data_detected: bool
    confidence: float
    needs_repeat: bool
    # CSS-161: the middle state between "not understood" (needs_repeat) and "sure". The widget shows
    # the transcript and asks "Stimmt das?" before the question goes to /api/answer.
    needs_confirmation: bool
    confirm_reason: ConfirmReason | None
    model: str
    duration_s: float
    latency_ms: int


def amount_roles(text: str, amounts: list[int | float]) -> list[AmountRole | None]:
    """The role of each amount, in order: the same pairing as the calculator's (CSS-138, CSS-186).

    An amount the caller named twice for two roles ("Franchise 1000, Rechnung 1000") gets each role once."""
    from src.amount_roles import paired_amounts  # import here: src.amount_roles imports src.stt.amounts

    left = {"franchise": paired_amounts(text, "franchise"), "bill": paired_amounts(text, "bill")}
    roles: list[AmountRole | None] = []
    for amount in amounts:
        role = next((r for r in ("franchise", "bill") if float(amount) in left[r]), None)
        if role:
            left[role].remove(float(amount))
        roles.append(role)
    return roles


def confirmation(needs_repeat: bool, confidence: float, amounts: list[int | float],
                 threshold: float) -> tuple[bool, ConfirmReason | None]:
    """Should the caller check the transcript before the bot answers? (CSS-161)

    needs_repeat wins: a transcript that was not understood is never offered for confirmation.
    Otherwise a confidence below `threshold` (STT_CONFIRM_CONFIDENCE) or any spoken amount asks for a
    check, because a misheard amount ends in a wrong calculation. Low confidence is named first when
    both apply, since then the whole sentence, not only the amounts, may be wrong.
    """
    if needs_repeat:
        return False, None
    if confidence < threshold:
        return True, "low_confidence"
    if amounts:
        return True, "amounts"
    return False, None


def _language(code: str) -> Language:
    # The model writes Standard German for Swiss German speech and reports "de" for both,
    # so gsw cannot be told apart from de here.
    return code if code in ("de", "fr", "it", "en") else "other"  # type: ignore[return-value]


class SttBusy(Exception):
    """The model is working on another request: a provisional transcript is skipped, never queued."""


class SttService:
    def __init__(self, backend: Backend, settings: Settings) -> None:
        self.backend = backend
        self.settings = settings
        # CSS-171: at most one provisional request at a time across all callers.
        self._partial_slot = threading.Lock()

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
        amounts = extract_amounts(text)
        needs_confirmation, confirm_reason = confirmation(
            needs_repeat, result.confidence, amounts, self.settings.confirm_confidence)
        return SttResult(
            request_id=str(uuid.uuid4()),
            language=_language(result.language),
            transcript_raw=text,
            transcript_de=text,  # the model already outputs Standard German (or French, Italian, English)
            amounts_chf=amounts,
            amount_roles=amount_roles(text, amounts),
            personal_data_detected=detect_personal_data(text),
            confidence=result.confidence,
            needs_repeat=needs_repeat,
            needs_confirmation=needs_confirmation,
            confirm_reason=confirm_reason,
            model=self.backend.name,
            duration_s=round(duration, 2),
            latency_ms=round((time.perf_counter() - t0) * 1000),
        )

    def transcribe_partial(self, data: bytes, language: str | None = None) -> str:
        """CSS-171: provisional text of the audio recorded so far, shown while the caller still speaks.

        Best effort only. It is skipped (SttBusy) when the model is busy or another provisional request
        runs, so it never makes a caller's final transcription wait in a queue. The text is never sent
        to the answer step: the final recording still goes through `transcribe` and its checks.
        `language` is the widget's language: short clips of Swiss German are otherwise often detected
        as French (Mac test, 5 Dec). The final transcription keeps auto-detection.
        """
        hint = language if language in ("de", "fr", "it", "en") else self.settings.language
        model_lock = getattr(self.backend, "_lock", None)
        if model_lock is not None and model_lock.locked():
            raise SttBusy
        if not self._partial_slot.acquire(blocking=False):
            raise SttBusy
        try:
            audio, _ = prepare(data, self.settings.min_speech_s, self.settings.max_audio_s)
            result = self.backend.transcribe(audio, hint)
            del audio
        finally:
            self._partial_slot.release()
        text = collapse_repeats(result.text)
        return "" if looks_hallucinated(text) else text
