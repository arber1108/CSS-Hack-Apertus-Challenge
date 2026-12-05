"""Manual test page for the "Stimmt das?" card (CSS-162, needs_confirmation from CSS-161).

Run: uv run python -m manual_tests.confirm_transcript
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/: the real <css-voicebot> widget
with a FAKE /api/stt (no Whisper) and the fake /api/answer of manual_tests/mvp_cards (no Apertus).
Press the mic, say anything, stop. Each recording gets the next fixed STT answer, in this order:
  1. "Rechnung 1000 Franken, Franchise 300. Wie viel zahle ich?" with amounts -> card with the chips
     "Rechnung CHF 1'000" / "Franchise CHF 300" (CSS-186: role word highlighted, real pairing).
     "Ja" sends it (fake calculation 370 / 630); "Korrigieren" lets you edit it and send it like a typed question.
  2. "Was ist der Unterschied zwischen Franchise und Selbstbehalt?", low confidence -> card without amounts.
  3. "Was ist eine Franchise?", sure and no amount -> no card, the answer comes at once.
  4. "Ich habe dieses Jahr schon 500 Franken bezahlt." -> card with the neutral chip "Betrag CHF 500".
Typed questions never show the card. The real check (Whisper) runs with the backend:
uv run --group search uvicorn src.api.main:app --port 8000, then http://localhost:8000.

Env: PORT (default 8772), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import itertools
import json
import os
import uuid
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import Handler as CardsHandler
from src.stt.service import amount_roles

CASES = [
    ("Rechnung 1000 Franken, Franchise 300. Wie viel zahle ich?", [1000, 300], 0.9, True, "amounts"),
    ("Was ist der Unterschied zwischen Franchise und Selbstbehalt?", [], 0.62, True, "low_confidence"),
    ("Was ist eine Franchise?", [], 0.93, False, None),
    ("Ich habe dieses Jahr schon 500 Franken bezahlt.", [500], 0.9, True, "amounts"),
]
_next = itertools.cycle(CASES)


def fake_stt() -> dict:
    text, amounts, confidence, confirm, reason = next(_next)
    return {"request_id": str(uuid.uuid4()), "language": "de", "transcript_raw": text, "transcript_de": text,
            "amounts_chf": amounts, "amount_roles": amount_roles(text, amounts), "personal_data_detected": False, "confidence": confidence,
            "needs_repeat": False, "needs_confirmation": confirm, "confirm_reason": reason,
            "model": "fake-stt", "duration_s": 3.0, "latency_ms": 400}


class Handler(CardsHandler):
    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/api/stt":
            self.rfile.read(int(self.headers.get("Content-Length", 0)))  # the audio is dropped unread
            self._send(200, json.dumps(fake_stt(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
            return
        super().do_POST()


if __name__ == "__main__":
    if needs_build():
        build()
    port = int(os.environ.get("PORT", "8772"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test 'Stimmt das?' card: {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
