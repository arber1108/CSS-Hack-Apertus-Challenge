"""Manual test page for the quick replies under a clarifying question (CSS-58, Figma screen 4).

Run: uv run python -m manual_tests.quick_replies
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/: the real <css-voicebot> widget,
with typed questions sent to a FAKE /api/answer on this page (no model, no STT). The clarifying
questions use the real wording (src/safe_templates.py, src/router/inputs.py) and `clarify_kind`.

Try:
  - "Wie viel zahle ich?"             -> Franchise/angerechnet question + 3 chips (amounts, screen 4)
      "Nein, erster Arztbesuch …"     -> sends a full sentence -> calculator table
      "Ja, es wurde schon …"          -> puts "Schon an die Franchise angerechnet: CHF " into the field
      "Das weiss ich nicht"           -> asks for a general example -> calculator table
  - "Franchise 350, Rechnung 800"     -> "CHF 350 gibt es nicht" + chips with the 6 adult Franchises
  - "Franchise 300, was zahle ich?"   -> bill missing: "Rechnungsbetrag eingeben" fills the field
  - "äh"                              -> not understood: the two generic quick replies as before
Language buttons FR/IT switch the chips too (the fake answer text stays German).
Voice and audio files do not work on this page (no STT here: "Server nicht erreichbar"); type instead.
Any other longer question gets a plain demo answer without chips.

Env: PORT (default 8768), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import re
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import Handler as CardsHandler, base, fake_answer as card_answer
from src.router.inputs import check_inputs
from src.safe_templates import template


def fake_answer(text: str) -> dict:
    q = text.lower()
    if any(w in q for w in ("angerechnet", "beispiel", "meine franchise ist", "rechnung beträgt", "imputé", "computato",
                            "exemple", "esempio", "franchise est", "franchigia è", "fattura ammonta", "facture s")):
        return card_answer("rechnung")
    if hit := check_inputs(text):
        return base("clarify", hit.reply, [], guardrails_triggered=["G10"], clarify_kind=hit.name)
    if re.search(r"\bzahle|\bkost|\bpay|\bpaie|\bpag", q):
        return base("clarify", template("clarify_amounts", "de"), [], guardrails_triggered=["G10"],
                    clarify_kind="amounts")
    if len(q.split()) <= 3:
        return base("clarify", template("clarify_unclear", "de"), [], not_sure_reasons=["router_unsure"],
                    guardrails_triggered=["G10"], clarify_kind="unclear")
    # Any other question (e.g. the suggestion about December): a plain answer, no chips.
    return card_answer(text)


class Handler(CardsHandler):
    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/api/stt":
            body = {"detail": "No speech to text on this test page: please type."}
            self._send(503, json.dumps(body).encode(), "application/json")
            return
        if self.path != "/api/answer":
            self._send(404, b"{}", "application/json")
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        answer = fake_answer(str(body.get("text", "")))
        self._send(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json; charset=utf-8")


if __name__ == "__main__":
    if needs_build():
        build()
    port = int(os.environ.get("PORT", "8768"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test quick replies (CSS-58): {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
