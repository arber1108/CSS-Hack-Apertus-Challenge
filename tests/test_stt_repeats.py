"""Whisper loops on repetitive audio; the transcript keeps at most three repeats in a row."""

from __future__ import annotations

from src.stt.service import SttService, collapse_repeats
from tests.conftest import FakeBackend, wav_bytes


def test_word_loop_is_cut():
    loop = "Test, " + ", ".join(["test"] * 200)
    assert collapse_repeats(loop) == "Test, test, test"


def test_phrase_loop_is_cut():
    text = "Ich habe eine Frage. " + "Vielen Dank. " * 6 + "Tschüss"
    assert collapse_repeats(text) == "Ich habe eine Frage. Vielen Dank. Vielen Dank. Vielen Dank. Tschüss"


def test_normal_speech_is_untouched():
    for text in (
        "Meine Franchise ist 300 Franken und ich habe 1000 Franken bezahlt.",
        "Ja ja, das stimmt.",
        "Wie viel zahle ich bei einer Arztrechnung von 200 Franken selbst?",
        "",
    ):
        assert collapse_repeats(text) == text


def test_service_applies_it(settings):
    service = SttService(FakeBackend(text=" ".join(["test"] * 50)), settings)
    assert service.transcribe(wav_bytes(2.0)).transcript_raw == "test test test"
