"""Decode uploaded audio and check it before transcription.

Bytes go to ffmpeg over stdin and PCM comes back over stdout, so normally nothing touches
the disk. Only formats that need seeking (MP4/M4A with the index at the end, as written by
some phones and recorders) are written to a private temporary file, which is deleted right
after decoding.
"""

from __future__ import annotations

import os
import subprocess
import tempfile

import numpy as np

from .config import SAMPLE_RATE


class AudioError(ValueError):
    """Audio the service refuses. `code` is stable, `message` is for logs, not for users."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


_FFMPEG_OUT = ["-f", "f32le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"]


def _ffmpeg(source: str, data: bytes | None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", source, *_FFMPEG_OUT],
            input=data, capture_output=True, check=False, timeout=30,
        )
    except FileNotFoundError as e:  # pragma: no cover - deployment error
        raise RuntimeError("ffmpeg is not installed") from e


def decode(data: bytes) -> np.ndarray:
    """Any format ffmpeg reads -> mono float32 at 16 kHz."""
    if not data:
        raise AudioError("empty_audio", "no audio data received")
    proc = _ffmpeg("pipe:0", data)
    if proc.returncode != 0 or not proc.stdout:
        # Seekable formats (MP4 with moov at the end) cannot be read from a pipe.
        fd, path = tempfile.mkstemp(suffix=".audio")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            proc = _ffmpeg(path, None)
        finally:
            os.unlink(path)
    if proc.returncode != 0 or not proc.stdout:
        raise AudioError("unreadable_audio", proc.stderr.decode(errors="replace")[:200])
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def voiced_seconds(audio: np.ndarray, frame_s: float = 0.03, threshold: float = 0.01) -> float:
    """Seconds of audio whose frame RMS is above a fixed level. Crude, but enough to catch
    empty or silent push-to-talk clips."""
    n = int(SAMPLE_RATE * frame_s)
    if len(audio) < n:
        return 0.0
    frames = audio[: len(audio) // n * n].reshape(-1, n)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    return float(np.count_nonzero(rms > threshold) * frame_s)


def prepare(data: bytes, min_speech_s: float, max_audio_s: float) -> tuple[np.ndarray, float]:
    """Decode, cut to max length and reject clips without enough speech.

    Returns (audio, original duration in seconds).
    """
    audio = decode(data)
    duration = len(audio) / SAMPLE_RATE
    audio = audio[: int(max_audio_s * SAMPLE_RATE)]
    if voiced_seconds(audio) < min_speech_s:
        raise AudioError("too_short", f"less than {min_speech_s} s of speech")
    return audio, duration
