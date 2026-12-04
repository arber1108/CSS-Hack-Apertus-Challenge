"""WSOLA tempo change (CSS-70): shorter audio, same pitch, streaming gives the same result."""

import numpy as np
import pytest

from src.tts.stretch import Stretcher, stretch

SR = 24_000


def tone(seconds: float, hz: float = 220.0) -> np.ndarray:
    t = np.arange(int(SR * seconds)) / SR
    return (0.5 * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def pitch(audio: np.ndarray) -> float:
    spectrum = np.abs(np.fft.rfft(audio[SR // 4: SR // 4 + SR // 2]))
    return np.argmax(spectrum) * SR / (SR // 2)


@pytest.mark.parametrize("speed", [1.1, 1.15, 1.3, 0.9])
def test_length_follows_speed_and_pitch_stays(speed):
    out = stretch(tone(3.0), speed, SR)
    assert abs(out.size - round(3.0 * SR / speed)) <= 1
    assert pitch(out) == pytest.approx(220.0, abs=2.5)


def test_streaming_in_chunks_matches_whole_clip():
    audio = tone(2.0) * np.linspace(0.2, 1.0, 2 * SR, dtype=np.float32)
    whole = stretch(audio, 1.15, SR)
    s = Stretcher(1.15, SR)
    parts = [s.feed(audio[i:i + 12_000]) for i in range(0, audio.size, 12_000)] + [s.flush()]
    assert np.allclose(np.concatenate(parts), whole, atol=1e-6)


def test_short_and_empty_input():
    assert stretch(np.zeros(0, np.float32), 1.15, SR).size == 0
    assert stretch(tone(0.01), 1.15, SR).size == round(0.01 * SR / 1.15)


def test_speed_one_is_untouched_and_bad_speed_rejected():
    audio = tone(0.5)
    assert np.array_equal(stretch(audio, 1.0, SR), audio)
    with pytest.raises(ValueError):
        Stretcher(3.0)
