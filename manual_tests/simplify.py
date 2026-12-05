"""Manual test page for the "Einfacher erklären" button (CSS-81).

Run: uv run python -m manual_tests.simplify
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/: the real <css-voicebot> widget,
with typed questions sent to a FAKE /api/answer on this page (no model, no STT). The normal answers
are the ones of manual_tests.mvp_cards; a request with `"style": "simple"` gets a fixed plainer text
after a 2 s delay, so the loading state can be seen. The terminal prints the style of each request.

Try:
  - "Was ist die Franchise?"   -> Anhören, Quellen (2), Einfacher erklären. Tap it: spinner, the
                                  button cannot be tapped twice, "Ich erkläre es einfacher …" below,
                                  then a new answer with the badge "Einfacher erklärt", its own
                                  Anhören / Quellen and no "Einfacher erklären". The first button stays off.
  - "rechnung"                 -> same on a calculation (the calculator table stays the same)
  - "empfehlen", "nummer", "zahnspange", "fieber"         -> no "Einfacher erklären" (fixed replies)
  - "fehler" then the button    -> the simpler request fails: error bubble, the button can be tapped again
  - Ask another question after a simpler answer: works as before; the question is never repeated in the chat
  - Narrow window (about 320 px): the button row wraps, nothing is cut off
  - FR / IT / EN switch: "Expliquer plus simplement" / "Spiega più semplice" / "Explain more simply"
  - Reload with a saved chat (chat list on the demo page): the simpler answer and the used button are kept

Env: PORT (default 8768), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import time
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import base
from manual_tests.mvp_cards import fake_answer as normal_answer
from manual_tests.sources import Handler as SourcesHandler

SIMPLE = {
    "explain": "Einfacher erklärt (Demo, kein Modell): Die Franchise ist ein fester Betrag. Den zahlen Sie jedes Jahr "
               "zuerst selbst, zum Beispiel CHF 300. Danach zahlen Sie von jeder Rechnung noch 10 % selbst. Das heisst "
               "Selbstbehalt. Mehr als CHF 700 im Jahr sind es aber nie.",
    "calculate": "Einfacher erklärt (Demo, kein Modell): Die Rechnung ist CHF 1'000. Zuerst zahlen Sie Ihre Franchise "
                 "von CHF 300 ganz selbst. Von den restlichen CHF 700 zahlen Sie 10 %, das sind CHF 70. Zusammen "
                 "zahlen Sie CHF 370. Den Rest, CHF 630, zahlt die Versicherung.",
}


class Handler(SourcesHandler):
    def do_POST(self) -> None:
        if self.path != "/api/answer":
            self._send(404, b"{}", "application/json")
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        text, style = str(body.get("text", "")), body.get("style")
        print(f"POST /api/answer style={style!r} history={len(body.get('history') or [])} turns")
        if style not in (None, "simple"):
            self._send(422, b'{"detail": "style"}', "application/json")
            return
        if "fehler" in text.lower() and style:
            self._send(502, b'{"detail": {"code": "llm_unavailable"}}', "application/json")
            return
        if "fehler" in text.lower():
            answer = base("explain", "Demo (kein Modell): Normale Antwort. Tippen Sie auf «Einfacher erklären», "
                          "die Anfrage schlägt absichtlich fehl.", ["bag-kostenbeteiligung"])
        else:
            answer = normal_answer(text)
        if style == "simple" and answer["route"] in SIMPLE:
            time.sleep(2)
            answer = {**answer, "answer_text": SIMPLE[answer["route"]]}
        self._send(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json; charset=utf-8")


if __name__ == "__main__":
    if needs_build():
        build()
    port = int(os.environ.get("PORT", "8768"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test CSS-81 Einfacher erklären: {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
