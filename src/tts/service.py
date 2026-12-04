"""Text to speech, end to end: checked answer text in, streamed 16-bit PCM out (CSS-70).

TTS only reads aloud what already passed the guardrails: the widget sends the answer text it got
from /api/answer. The text is normalised (numbers as words, no links), split into sentences and
synthesised one sentence after the other, so the first sentence plays while the rest is made.
Nothing is stored; text and audio live in memory for the duration of the request.

All synthesis runs on one dedicated worker thread: MLX state is bound to the thread that uses it,
and one request at a time keeps the GPU from being shared by two generations.
"""

from __future__ import annotations

import io
import queue
import struct
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from src.guardrails import detect_language

from .backends import TtsBackend
from .config import DEFAULT_VOICE, TtsSettings
from .normalize import base_language, normalize, split_sentences
from .stretch import Stretcher

_END = object()


def pick_language(text: str, hint: str | None) -> str:
    """The language the answer is written in wins; then the caller's language; then German."""
    return detect_language(text) or base_language(hint)


def to_pcm16(audio: np.ndarray) -> bytes:
    return (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()


def wav_header(sample_rate: int, data_bytes: int | None = None) -> bytes:
    """44-byte WAV header for mono 16-bit PCM. data_bytes None = streamed, length unknown."""
    size = 0xFFFFFFFF if data_bytes is None else data_bytes
    riff = 0xFFFFFFFF if data_bytes is None else 36 + data_bytes
    return (b"RIFF" + struct.pack("<I", riff) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, sample_rate,
            sample_rate * 2, 2, 16) + b"data" + struct.pack("<I", size))


class Synthesis:
    """One running synthesis: a bounded queue between the TTS worker thread and the HTTP response.

    cancel() (client disconnected or pressed stop) makes the worker stop after the current audio
    chunk, so the next request does not wait for the rest of an answer nobody listens to.
    """

    def __init__(self, maxsize: int = 64) -> None:
        self._chunks: queue.Queue = queue.Queue(maxsize=maxsize)
        self.cancelled = threading.Event()

    def put(self, item: object, force: bool = False) -> bool:
        """Worker side. False if cancelled (the item is dropped). Never blocks forever."""
        while force or not self.cancelled.is_set():
            try:
                self._chunks.put(item, timeout=0.1)
                return True
            except queue.Full:
                if force:
                    self._drop_one()
        return False

    def next_chunk(self) -> bytes | None:
        """Consumer side: next PCM chunk, None at the end or after cancel(). Re-raises worker errors."""
        if self.cancelled.is_set():
            return None
        item = self._chunks.get()
        if item is _END or self.cancelled.is_set():
            return None
        if isinstance(item, Exception):
            raise item
        return item

    def cancel(self) -> None:
        self.cancelled.set()
        self._drop_one()
        try:
            self._chunks.put_nowait(_END)  # wakes a consumer blocked in next_chunk()
        except queue.Full:
            pass

    def _drop_one(self) -> None:
        try:
            self._chunks.get_nowait()
        except queue.Empty:
            pass


class TtsService:
    def __init__(self, backend: TtsBackend, settings: TtsSettings) -> None:
        self.backend = backend
        self.settings = settings
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tts")

    @property
    def sample_rate(self) -> int:
        return self.backend.sample_rate

    def prepare(self, text: str, lang: str | None) -> tuple[str, list[str]]:
        """(language, sentences to speak). Empty list if nothing speakable is left."""
        language = pick_language(text, lang)
        return language, split_sentences(normalize(text, language))

    def warm_up(self) -> None:
        """Load the weights and compile kernels before the first real request."""
        for _ in self.stream(["Grüezi."], "de"):
            pass

    def start(self, sentences: list[str], language: str) -> Synthesis:
        """Starts synthesis on the TTS worker thread; read chunks with next_chunk(), stop with cancel()."""
        synthesis = Synthesis()
        voice = self.settings.voices.get(language, DEFAULT_VOICE)
        speed = self.settings.speed

        def work() -> None:
            try:
                for sentence in sentences:
                    stretcher = Stretcher(speed, self.sample_rate) if speed != 1.0 else None
                    for audio in self.backend.stream(sentence, language, voice):
                        if stretcher:
                            audio = stretcher.feed(audio)
                        if synthesis.cancelled.is_set() or not synthesis.put(to_pcm16(audio)):
                            return  # client gone: free the worker for the next request at once
                    if stretcher and not synthesis.put(to_pcm16(stretcher.flush())):
                        return
            except Exception as error:  # noqa: BLE001 - handed to the consumer
                synthesis.put(error)
            finally:
                synthesis.put(_END, force=True)

        self._worker.submit(work)
        return synthesis

    def stream(self, sentences: list[str], language: str) -> Iterator[bytes]:
        """PCM16 chunks. Stops synthesis when the consumer closes the iterator."""
        synthesis = self.start(sentences, language)
        try:
            while (chunk := synthesis.next_chunk()) is not None:
                yield chunk
        finally:
            synthesis.cancel()

    def synthesize_wav(self, text: str, lang: str | None = None) -> bytes:
        """The whole answer as one WAV file (tests and scripts)."""
        language, sentences = self.prepare(text, lang)
        pcm = b"".join(self.stream(sentences, language))
        buf = io.BytesIO()
        buf.write(wav_header(self.sample_rate, len(pcm)))
        buf.write(pcm)
        return buf.getvalue()
