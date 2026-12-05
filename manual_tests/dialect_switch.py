"""Manual test page for the experimental "Mundart (experimentell)" switch (CSS-133, Figma 9b/9c) and the
greyed-out "Anhören" under Swiss German answers (CSS-180).

Run: uv run python -m manual_tests.dialect_switch
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/?dialect=1: the real <css-voicebot>
widget, with typed questions sent to a FAKE /api/answer on this page (no model, no STT). The fake answer
says whether the request carried `"dialect": "gsw"`; the terminal prints it for each request too.

Try:
  - Open the assistant, "Akzeptieren", then the (i) button in the header: under "Souverän betrieben"
    there is a card "Experiment" with the switch "Mundart (experimentell)", off.
  - Tap the row (or Tab to it and press Space): the thumb moves right, the track turns navy, the
    sub-line says "An: …". Back to the chat, ask "Was ist die Franchise?": the answer starts with
    "dialect=gsw". Switch it off again: the next answer starts with "dialect=–".
  - Open http://127.0.0.1:<PORT>/ without ?dialect=1: no "Experiment" card, every answer says "dialect=–".
  - FR / IT / EN switch: the card is translated and says only German answers change.
  - Reload: the switch is off again (kept in this window only, nothing stored).
  - Narrow window (about 320 px) and 200 % text: the sub-line wraps, the switch keeps its size.
  CSS-180 (no Swiss German voice):
  - Switch on, ask "Was ist die Franchise?": the answer is Swiss German, "Anhören" under it is greyed out
    (50 %), nothing is read aloud, a click does nothing; hovering shows "Vorlesen auf Mundart noch nicht
    verfügbar", and Tab to it: a screen reader says "Anhören: Vorlesen auf Mundart noch nicht verfügbar".
  - Switch off, ask again: "Anhören" is normal (this page has no voice, so it goes back to idle at once).
  - Switch off, type Swiss German ("Was isch d Franchise und wie vill muess i zahle?"): greyed out again,
    as for a caller who writes Swiss German (CSS-92).
  - The sub-line of the switch says Mundart answers cannot be read aloud yet (no "Vorlesen bleibt Hochdeutsch").

Env: PORT (default 8772), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import fake_answer
from manual_tests.sources import Handler as SourcesHandler
from src.dialect import is_swiss_german

SWISS_ANSWER = "D Franchise isch dr Betrag, wo Si jedes Johr zersch sälber zahled. Erscht dänn zahlt d Versicherig."


class Handler(SourcesHandler):
    def do_POST(self) -> None:  # noqa: N802
        if self.path not in ("/api/answer", "/api/answer/stream"):
            self._send(404, b"{}", "application/json")
            return
        if self.path == "/api/answer/stream":  # no stream here: the widget falls back to /api/answer
            self._send(404, b"{}", "application/json")
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        dialect = body.get("dialect")
        print(f"POST /api/answer lang={body.get('lang')!r} dialect={dialect!r}")
        if dialect not in (None, "gsw"):
            self._send(422, b'{"detail": "dialect"}', "application/json")
            return
        text = str(body.get("text", ""))
        answer = fake_answer(text)
        if dialect == "gsw" or is_swiss_german(text):  # CSS-180: as the server marks a Swiss German answer
            answer = {**answer, "answer_text": SWISS_ANSWER, "dialect": "gsw"}
        answer = {**answer, "answer_text": f"[dialect={dialect or '–'}] " + answer["answer_text"]}
        self._send(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json; charset=utf-8")


if __name__ == "__main__":
    if needs_build():
        build()
    port = int(os.environ.get("PORT", "8772"))
    url = f"http://127.0.0.1:{port}/?dialect=1"
    print(f"Manual test CSS-133 Mundart switch: {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
