"""Faster speech without a higher pitch (CSS-70): WSOLA time stretch in plain numpy.

Qwen3-TTS 0.6B CustomVoice ignores "speak faster" instructions (tested 4 Dec: same length with
and without), so the tempo is changed after synthesis. WSOLA cuts the audio into overlapping
40 ms frames and lays them out closer together; each frame is shifted by up to 10 ms so that it
lines up with the previous one, which keeps the pitch and avoids clicks.

Streaming: feed() takes the model's audio chunks as they come and returns what is ready, so the
first audio still plays early; flush() returns the rest at the end of a sentence.
"""

from __future__ import annotations

import numpy as np


class Stretcher:
    def __init__(self, speed: float, sample_rate: int = 24_000) -> None:
        if not 0.5 <= speed <= 2.0:
            raise ValueError(f"speed must be between 0.5 and 2.0, not {speed}")
        self.speed = speed
        self.frame = int(sample_rate * 0.04) // 2 * 2  # 40 ms, even
        self.hop = self.frame // 2  # synthesis hop
        self.delta = int(sample_rate * 0.01)  # search range 10 ms
        self._window = np.hanning(self.frame + 1)[:-1].astype(np.float32)  # periodic: sums to 1 at hop N/2
        self._buf = np.zeros(0, dtype=np.float32)
        self._start = 0  # absolute input index of _buf[0]
        self._k = 0  # frames written
        self._prev = 0  # absolute input index of the last frame taken
        self._tail = np.zeros(self.hop, dtype=np.float32)
        self._fed = 0
        self._emitted = 0

    def feed(self, audio: np.ndarray) -> np.ndarray:
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        self._fed += audio.size
        self._buf = np.concatenate([self._buf, audio])
        out = self._run()
        self._emitted += out.size
        return out

    def flush(self) -> np.ndarray:
        """The rest of the audio; the stretcher is used up afterwards."""
        self._buf = np.concatenate([self._buf, np.zeros(self.frame + 2 * self.delta + self.hop, np.float32)])
        out = np.concatenate([self._run(), self._tail])
        rest = max(0, round(self._fed / self.speed) - self._emitted)
        self._emitted += min(rest, out.size)
        return out[:rest]

    def _run(self) -> np.ndarray:
        out = []
        end = self._start + self._buf.size
        while True:
            target = round(self._k * self.hop * self.speed)
            if self._k == 0:
                pos = 0
                if self.frame > end:
                    break
            else:
                natural = self._prev + self.hop  # what would follow the last frame without stretching
                lo = max(target - self.delta, 0)
                hi = target + self.delta + self.frame
                if hi > end or natural + self.frame > end:
                    break
                seg = self._buf[lo - self._start:hi - self._start]
                tmpl = self._buf[natural - self._start:natural - self._start + self.frame]
                pos = lo + int(np.argmax(np.correlate(seg, tmpl, mode="valid")))
            frame = self._buf[pos - self._start:pos - self._start + self.frame] * self._window
            out.append(self._tail + frame[:self.hop])
            self._tail = frame[self.hop:].copy()
            self._prev = pos
            self._k += 1
        keep = min(round(self._k * self.hop * self.speed) - self.delta, self._prev + self.hop)
        if keep > self._start:
            self._buf = self._buf[keep - self._start:]
            self._start = keep
        return np.concatenate(out) if out else np.zeros(0, np.float32)


def stretch(audio: np.ndarray, speed: float, sample_rate: int = 24_000) -> np.ndarray:
    """Whole clip at once (tests, scripts)."""
    if speed == 1.0:
        return np.asarray(audio, dtype=np.float32)
    s = Stretcher(speed, sample_rate)
    return np.concatenate([s.feed(audio), s.flush()])
