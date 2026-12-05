"""Live trace of the answer pipeline for the visualizer page /pipeline (demo and pitch tool).

Off unless PIPELINE_TRACE=1. When on, every answer turn (/api/answer, /api/answer/stream,
/api/bill/answer) publishes small events while it runs: the turn starts, a model or search step
starts and ends, the input checks pass, a fixed reply ends the turn early, a sentence is streamed, a
draft is written again, the final answer. Subscribers (GET /api/trace, server-sent events) get them live.

Nothing is stored: there is no buffer, no file and no log. An event that no browser is listening for
is dropped at once. The caller's text and the answer text are part of the events only while the flag
is on, so the page can show the real question; keep the flag off in production (CSS-30, arc42 AD10).

The pipeline code calls `emit(...)`; it does nothing when the flag is off or no turn is active in
this thread. `begin()` / `end()` mark the turn of the current thread (the API runs each turn in its
own worker thread).
"""

from __future__ import annotations

import os
import queue
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

_local = threading.local()
_lock = threading.Lock()
_subscribers: list[queue.Queue] = []
MAX_QUEUE = 500  # a stuck browser tab never holds more than this; older events for it are dropped


def enabled() -> bool:
    return os.environ.get("PIPELINE_TRACE", "").strip().lower() in ("1", "true", "on", "yes")


def subscribe() -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=MAX_QUEUE)
    with _lock:
        _subscribers.append(q)
    return q


def unsubscribe(q: queue.Queue) -> None:
    with _lock:
        if q in _subscribers:
            _subscribers.remove(q)


def listeners() -> int:
    with _lock:
        return len(_subscribers)


def _publish(event: dict) -> None:
    with _lock:
        targets = list(_subscribers)
    for q in targets:
        try:
            q.put_nowait(event)
        except queue.Full:
            pass


def current() -> str | None:
    return getattr(_local, "turn", None)


def begin(endpoint: str, **data: Any) -> str | None:
    """Start a traced turn in this thread; returns its id (None when tracing is off)."""
    if not enabled():
        _local.turn = None
        return None
    turn = uuid.uuid4().hex[:8]
    _local.turn = turn
    _local.started = time.perf_counter()
    emit("turn_start", endpoint=endpoint, **data)
    return turn


def end(**data: Any) -> None:
    """Close the traced turn of this thread (final answer or error)."""
    if current() is None:
        return
    emit("turn_end", **data)
    _local.turn = None


@contextmanager
def turn(endpoint: str, **data: Any) -> Iterator[str | None]:
    """begin() ... end(); an exception ends the turn with an error event and is raised again."""
    turn_id = begin(endpoint, **data)
    try:
        yield turn_id
    except Exception as error:
        end(error=type(error).__name__)
        raise
    finally:
        if current() == turn_id and turn_id is not None:
            end()


def emit(kind: str, **data: Any) -> None:
    """Publish one event of the current turn; no-op when tracing is off or nobody listens."""
    turn_id = current()
    if turn_id is None or not _subscribers:
        return
    started = getattr(_local, "started", time.perf_counter())
    _publish({"turn": turn_id, "kind": kind, "t": round(time.perf_counter() - started, 3), **data})


__all__ = ["begin", "emit", "enabled", "end", "listeners", "subscribe", "turn", "unsubscribe"]
