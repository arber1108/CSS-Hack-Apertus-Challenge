"""Streaming of the 70B answer, sentence by sentence, behind the post-checks (CSS-62, arc42 AD20).

The 70B writes the answer JSON token by token. `AnswerTextReader` pulls the growing `answer_text` out
of the unfinished JSON, `SentenceGate` lets a sentence through only when it is complete and the
checks that work on single sentences pass on all text shown so far:

- C-REC (no recommendation), C-MED (no drug, dose or severity), C-BIND (nothing binding),
  C-PII (no personal data), C-HAND (no "we pass it on"), C-LANG (caller's language)
- C-NUM (every amount from the calculator, the caller or a source in the prompt)

The first failure stops the stream for this turn: nothing more is shown until the full answer has
passed every check (src/guardrails.py, incl. C-SRC, C-LEN, C-ASM). The final answer then replaces the
streamed text in the widget, also when the post-checks changed or replaced it. So a sentence on screen
has always passed the sentence checks, and a failed full check never stays on screen.

    stream = Llm.from_env().stream_call     # (messages, schema) -> iterator of text chunks
    respond(text, lang, on_text=print, stream=stream)
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Iterator, Sequence

from src.guardrails import Turn, _id_paren, c_bind, c_child, c_doc, c_half, c_hand, c_lang, c_line, c_med, c_num, c_paid, c_pii, c_prem, c_rec

# (messages, schema) -> text chunks of the model's reply. Replace in tests.
StreamCall = Callable[[list[dict[str, str]], dict], Iterable[str]]
TextSink = Callable[[str], None]

# c_doc and c_paid (CSS-139): a "Quelle:" line or a wrong used-up sentence is not shown live; the final answer
# drops it (guardrails._drop_label_and_paid).
SENTENCE_CHECKS = (c_rec, c_med, c_prem, c_half, c_child, c_line, c_bind, c_pii, c_hand, c_lang, c_num, c_doc, c_paid)

_KEY = re.compile(r'"answer_text"\s*:\s*"')
# A sentence or list line is complete at . ? ! : followed by white space, or at a line break.
_BOUNDARY = re.compile(r"[.?!:]\s+|\n")


class AnswerTextReader:
    """The `answer_text` string of a JSON object that is still being written."""

    def __init__(self) -> None:
        self.raw = ""
        self.closed = False  # the closing quote of answer_text has arrived: the text is complete

    def feed(self, chunk: str) -> str:
        """Add a chunk; return the decoded answer text so far ('' before the key appears)."""
        self.raw += chunk
        m = _KEY.search(self.raw)
        if not m:
            return ""
        body = self.raw[m.end():]
        out, i = [], 0
        while i < len(body):
            ch = body[i]
            if ch == '"':
                self.closed = True
                break
            if ch == "\\":
                esc = body[i:i + 6] if body[i + 1:i + 2] == "u" else body[i:i + 2]
                if len(esc) < 2 or (esc[1] == "u" and len(esc) < 6):
                    break  # escape not complete yet
                try:
                    out.append(json.loads(f'"{esc}"'))
                except json.JSONDecodeError:
                    out.append(esc[1:])
                i += len(esc)
                continue
            out.append(ch)
            i += 1
        return "".join(out)


def complete_part(text: str) -> str:
    """The text up to the last complete sentence or line; the rest is still being written."""
    end = 0
    for m in _BOUNDARY.finditer(text):
        end = m.start() + 1 if text[m.start()] != "\n" else m.start()
    return text[:end].rstrip()


class SentenceGate:
    """Shows complete sentences that pass the sentence checks; stops for good at the first failure."""

    def __init__(self, sink: TextSink, *, prefix: str = "", allowed_sources: Sequence[str] = (),
                 calculator_output: dict | None = None, transcript: str = "", input_language: str | None = None,
                 max_factor_lines: int | None = None) -> None:
        self.sink = sink
        self.prefix = prefix.strip()
        self.allowed_sources = list(allowed_sources)
        self.calculator_output = calculator_output
        self.transcript = transcript
        self.input_language = input_language
        self.max_factor_lines = max_factor_lines
        self.shown = ""
        self.stopped = False
        self.failed: list[str] = []

    def offer(self, text: str, complete: bool = False) -> None:
        """`complete`: the whole answer_text has arrived, so its last sentence is finished too."""
        if self.stopped:
            return
        ready = text.strip() if complete else complete_part(text)
        # Source IDs in brackets are not shown live either; the final answer drops them too (Mac re-test of PR 364).
        ready = _id_paren().sub("", ready).strip()
        if self.max_factor_lines is not None:
            ready = _cap_lines(ready, self.max_factor_lines)
        if not ready or ready == self.shown:
            return
        turn = Turn(
            # The sources are not known before the JSON is done: all sources in the prompt count (C-NUM).
            {"answer_text": ready, "route": "explain", "sources": self.allowed_sources},
            None, self.calculator_output, self.transcript, self.input_language,
        )
        failures = [r["id"] for check in SENTENCE_CHECKS if not (r := check(turn))["passed"]]
        if failures:
            self.stopped, self.failed = True, failures
            return
        self.shown = ready
        self.sink(f"{self.prefix} {ready}".strip())

    def start(self) -> None:
        """Show the fixed empathy sentence (G15) before the model's first word, if there is one."""
        if self.prefix:
            self.sink(self.prefix)


def _cap_lines(text: str, limit: int) -> str:
    kept, factors = [], 0
    for line in text.splitlines():
        if line.lstrip().startswith("- "):
            factors += 1
            if factors > limit:
                continue
        kept.append(line)
    return "\n".join(kept)


def read_stream(chunks: Iterable[str], gate: SentenceGate | None) -> str:
    """Feed the model's chunks through the gate; return the whole reply text for parse_json."""
    reader = AnswerTextReader()
    parts: list[str] = []
    for chunk in chunks:
        parts.append(chunk)
        text = reader.feed(chunk)
        if gate and text:
            gate.offer(text, complete=reader.closed)
    return "".join(parts)


def sse_chunks(lines: Iterator[str]) -> Iterator[str]:
    """Text deltas from an OpenAI-compatible `stream: true` reply (server-sent events)."""
    for line in lines:
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            event = json.loads(data)
        except json.JSONDecodeError:
            continue
        for choice in event.get("choices") or []:
            delta = (choice.get("delta") or {}).get("content")
            if delta:
                yield delta


__all__ = ["AnswerTextReader", "SentenceGate", "StreamCall", "complete_part", "read_stream", "sse_chunks"]
