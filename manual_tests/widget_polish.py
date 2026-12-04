"""Manual test page for the friendlier, more interactive widget (CSS-69).

Run: uv run python -m manual_tests.widget_polish
Opens http://127.0.0.1:<PORT>/ with the real <css-voicebot> widget against FAKE /api/answer and /api/stt
(no model, no gateway), with an artificial delay so the loading state can be seen.

Check by hand:
  1. Greeting says "Guten Morgen / Tag / Abend" by your clock; the bot avatar smiles; suggestions have icons
     and lift a little on hover.
  2. Press a suggestion: a status line changes every 3 s ("Ich suche in den Quellen ...", "Ich prüfe ...",
     "Ich formuliere ...", "Gleich fertig ...") above a shimmering placeholder. Then the answer parts slide in
     one after another.
  3. Type "rechnung": calculator table, the "Ihr Anteil" row glows once.
  4. Under the last answer: "War das hilfreich?" with thumbs. A thumb shows a thank-you; nothing is sent.
  5. Mic: bars move with your voice, the timer counts up. After "Fertig" the fake STT returns a fixed
     transcript and the status line starts with "Ich schreibe auf, was Sie gesagt haben ...".
  6. Error texts: stop this server and send a question: the friendlier offline message appears.
  7. With "Reduce motion" turned on in the OS, nothing animates.
Keywords for the other cards are the same as in manual_tests/mvp_cards.py.

Env: PORT (default 8769), DELAY seconds per request (default 8), REBUILD=1, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import time
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import Handler as CardsHandler

DELAY = float(os.environ.get("DELAY", "8"))
FAKE_STT = {"transcript_raw": "Wie viel muss ich von meiner Rechnung selber zahlen?", "needs_repeat": False,
            "amounts_chf": [], "personal_data_detected": False, "model": "fake-stt", "language": "de",
            "latency_ms": 1200}


class Handler(CardsHandler):
    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/api/stt":
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            time.sleep(min(DELAY, 2))
            self._send(200, json.dumps(FAKE_STT).encode(), "application/json")
            return
        time.sleep(DELAY)
        super().do_POST()


if __name__ == "__main__":
    if needs_build():
        build()
    port = int(os.environ.get("PORT", "8769"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test widget polish (CSS-69): {url}  (delay {DELAY:g} s, Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
