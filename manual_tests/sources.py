"""Manual test page for the source list under every answer (CSS-37).

Run: uv run python -m manual_tests.sources
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/?answer-api: the real
<css-voicebot> widget, with typed questions sent to a FAKE /api/answer on this page. The fake
answer text is fixed; the source list is real: `src.sources.cite(...)` on src/knowledge/index.json,
the same function the answer stage uses. No model, no STT (voice and upload do not work here).

Try:
  - "Was ist die Franchise?"            -> 2 sources (BAG, KVG Art. 64), both clickable
  - "Wie viel zahle ich bei CHF 1000?"  -> 3 sources, one without link (sample bills: repo file)
  - "Hallo"                             -> no sources, no source box (e.g. clarify)
  - FR / IT switch: label "Sources" / "Fonti"
  - Links open in a new tab; the source box stays small under the bubble.

Env: PORT (default 8766), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import mimetypes
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from manual_tests.chat_widget import DIST, build
from src.sources import cite

WIDGET_DIR = DIST.parent

DEMO = {
    "de": "Demo-Antwort (Testseite CSS-37, kein Modell): Die Franchise ist der feste Betrag pro Jahr, den Sie selbst zahlen.",
    "fr": "Réponse de démo (page de test CSS-37, sans modèle) : la franchise est le montant fixe par année que vous payez vous-même.",
    "it": "Risposta demo (pagina di test CSS-37, senza modello): la franchigia è l'importo fisso annuo che paga lei stesso.",
}


def fake_answer(text: str, lang: str) -> dict:
    """Stage-2 answer JSON with a fixed text and real sources picked by keyword."""
    q = text.lower()
    if any(w in q for w in ("chf", "rechnung", "zahle", "facture", "fattura")):
        ids = ["bag-kostenbeteiligung", "law-kvv-art-93-103-104", "challenge-sample-bills"]
    elif any(w in q for w in ("franchise", "franchigia", "selbstbehalt", "quote-part", "aliquota")):
        ids = ["bag-kostenbeteiligung", "law-kvg-art-64"]
    else:
        return {"route": "clarify", "language": lang, "answer_text": "Können Sie Ihre Frage genauer stellen?", "sources": []}
    return {"route": "answer", "language": lang, "answer_text": DEMO.get(lang, DEMO["de"]), "sources": cite(ids)}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        name = self.path.split("?", 1)[0].lstrip("/") or "index.html"
        path = (WIDGET_DIR / name).resolve()
        if WIDGET_DIR.resolve() not in path.parents or not path.is_file():
            self._send(404, b"not found", "text/plain")
            return
        self._send(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/answer":
            self._send(404, b"{}", "application/json")
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        answer = fake_answer(str(body.get("text", "")), str(body.get("lang", "de")))
        self._send(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json; charset=utf-8")


if __name__ == "__main__":
    if os.environ.get("REBUILD") or not DIST.exists():
        build()
    port = int(os.environ.get("PORT", "8766"))
    url = f"http://127.0.0.1:{port}/?answer-api"
    print(f"Manual test CSS-37 sources: {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
