"""Manual test page for the streamed answer in the widget (CSS-96, CSS-98, arc42 AD20).

Run: uv run python -m manual_tests.streaming
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/: the real <css-voicebot> widget
against a FAKE /api/answer/stream on this page (no model, no gateway). The fake sends the answers of
manual_tests/mvp_cards.py sentence by sentence, like the real endpoint: `text` events with the answer
so far, then one `final` event with the full answer JSON.

Check by hand:
  1. Press a suggestion or type "franchise": the status line shows for ~1.5 s, then the first sentence
     appears in the bubble with three dots after it; more sentences follow; then the dots go, and the
     buttons "Anhören" / "Quellen (n)" appear. The text does not jump or flicker when the final arrives.
  2. Type "rechnung": sentences stream, then the calculation card appears with the final answer.
  3. Type "falsch": one sentence streams, then the final answer is a different, fixed text (as when a
     post-check fails): the streamed sentence is replaced, nothing of it stays.
  4. Type "nochmals": one sentence streams, then the bubble goes back to "Ich prüfe die Antwort
     nochmals …" for ~2 s (the `reset` event of CSS-98), then the final answer.
  5. Type "fieber": no streaming (fixed reply), the answer comes at once as before.
  6. Type "fehler": a sentence streams, then an `error` event: the offline text replaces it.
  CSS-114 (scroll): with a small window, "rechnung" and "empfehlen" follow the bottom while short; once
     the answer is taller than the chat, its first line stays at the top and the view stops following.
     After the answer, its first line is visible, not its end. A new question scrolls to the bottom.
  7. Add `?no-stream` to the URL: no streaming, the whole answer comes at the end (plain /api/answer).

Env: PORT (default 8771), STEP seconds between sentences (default 0.8), REBUILD=1, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import re
import time
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import Handler as CardsHandler, base, fake_answer

STEP = float(os.environ.get("STEP", "0.8"))
_SENTENCE = re.compile(r"(?<=[.?!:])\s+|\n")


def sentences(text: str) -> list[str]:
    """The growing text after each sentence, like the server's `text` events."""
    out, end = [], 0
    for m in _SENTENCE.finditer(text):
        out.append(text[:m.start()].rstrip())
        end = m.end()
    return [*out, text] if end < len(text) else out or [text]


class Handler(CardsHandler):
    def _event(self, event: str, data: dict) -> None:
        self.wfile.write(f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
        self.wfile.flush()

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/answer/stream":
            super().do_POST()
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        q = str(body.get("text", "")).lower()
        answer = fake_answer(q)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        time.sleep(1.5)  # router, retrieval, first token
        if answer["route"] == "medical_referral":  # fixed replies are not streamed
            self._event("final", {"answer": answer})
            return
        parts = sentences(answer["answer_text"])
        if any(w in q for w in ("falsch", "fehler", "nochmals")):
            parts = parts[:1]
        for part in parts:
            self._event("text", {"text": part})
            time.sleep(STEP)
        if "fehler" in q:
            self._event("error", {"code": "llm_unavailable"})
            return
        if "nochmals" in q:
            self._event("reset", {})
            time.sleep(2)
        if "falsch" in q:
            answer = base("handover", "Demo (kein Modell): Dazu kann ich keine verlässliche Antwort geben. "
                          "Der Kundenservice hilft Ihnen gerne weiter.", [],
                          handover={"summary_for_caller": "Frage zur Kostenbeteiligung.",
                                    "contact": "Kundenservice 0844 277 277", "reason": "post_check_failed"})
        self._event("final", {"answer": answer})


if __name__ == "__main__":
    if needs_build():
        build()
    port = int(os.environ.get("PORT", "8771"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test streaming (CSS-96): {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
