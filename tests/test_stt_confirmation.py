"""CSS-161: needs_confirmation, the middle state between "not understood" and "sure"."""

import pytest

from src.stt.service import SttService, confirmation
from tests.conftest import FakeBackend, wav_bytes


def run(settings, text: str, confidence: float):
    return SttService(FakeBackend(text, confidence=confidence), settings).transcribe(wav_bytes(2.0))


def test_sure_without_amount_needs_nothing(settings):
    r = run(settings, "Was ist der Unterschied zwischen Franchise und Selbstbehalt?", 0.9)
    assert (r.needs_repeat, r.needs_confirmation, r.confirm_reason) == (False, False, None)


def test_sure_with_amount_asks_to_confirm(settings):
    r = run(settings, "Rechnung tausend Franken, Franchise dreihundert", 0.9)
    assert r.amounts_chf == [1000, 300]
    assert (r.needs_repeat, r.needs_confirmation, r.confirm_reason) == (False, True, "amounts")


def test_unsure_asks_to_confirm(settings):
    r = run(settings, "Was ist der Unterschied zwischen Franchise und Selbstbehalt?", 0.6)
    assert (r.needs_repeat, r.needs_confirmation, r.confirm_reason) == (False, True, "low_confidence")


def test_unsure_with_amount_names_low_confidence_first(settings):
    r = run(settings, "Meine Franchise ist dreihundert Franken.", 0.6)
    assert (r.needs_confirmation, r.confirm_reason) == (True, "low_confidence")


def test_very_unsure_asks_to_repeat_not_to_confirm(settings):
    r = run(settings, "Meine Franchise ist dreihundert Franken.", 0.3)
    assert (r.needs_repeat, r.needs_confirmation, r.confirm_reason) == (True, False, None)


def test_empty_transcript_repeats(settings):
    r = run(settings, "Untertitel im Auftrag des ZDF", 0.9)  # hallucination -> empty
    assert (r.needs_repeat, r.needs_confirmation) == (True, False)


@pytest.mark.parametrize(("repeat", "conf", "amounts", "expected"), [
    (False, 0.9, [], (False, None)),
    (False, 0.9, [1000], (True, "amounts")),
    (False, 0.74, [], (True, "low_confidence")),
    (False, 0.75, [], (False, None)),  # the threshold itself counts as sure
    (True, 0.2, [1000], (False, None)),
])
def test_confirmation_rule(repeat, conf, amounts, expected):
    assert confirmation(repeat, conf, amounts, 0.75) == expected


def test_threshold_comes_from_the_environment(monkeypatch):
    from src.stt.config import Settings
    monkeypatch.setenv("STT_CONFIRM_CONFIDENCE", "0.6")
    assert Settings.from_env().confirm_confidence == 0.6
    monkeypatch.delenv("STT_CONFIRM_CONFIDENCE")
    assert Settings.from_env().confirm_confidence == 0.75
