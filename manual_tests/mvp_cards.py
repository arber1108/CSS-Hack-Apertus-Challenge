"""Manual test page for the answer cards of the Figma mockup (MVP, screens 5 to 8).

Run: uv run python -m manual_tests.mvp_cards
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/: the real <css-voicebot> widget,
with typed questions sent to a FAKE /api/answer on this page (no model, no STT). Each keyword below
returns one fixed stage-2 answer JSON, so every card can be checked without the Apertus gateway.
Sources are real: `src.sources.cite(...)`, the same function the answer stage uses.

Try (type the word, or press a suggestion):
  - "rechnung"   -> calculator table, "Ihr Anteil" highlighted, note + source chips (screen 5)
  - "empfehlen"  -> factors as numbered rows, priminfo + CSS buttons (screen 6)
  - "nummer"     -> handover: summary card + Kundenservice and my.css.ch rows (screen 7)
  - "zahnspange" -> dashed "not sure" card + two quick replies (screen 8)
  - "fieber"     -> medical referral: medical line + 144 rows
  - anything else -> plain answer with source chips
Phone and web links only open; nothing is sent anywhere (no live handover, decision 4 Dec).

Env: PORT (default 8767), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.sources import Handler as SourcesHandler
from src.sources import cite


def base(route: str, text: str, ids: list[str], **extra) -> dict:
    return {"route": route, "language": "de", "answer_text": text, "calculation": [], "assumptions": [],
            "sources": cite(ids), "uncertainty": None, "handover": None, "guardrails_triggered": [],
            "not_sure_reasons": [], **extra}


def fake_answer(text: str) -> dict:
    q = text.lower()
    if any(w in q for w in ("rechnung", "zahle", "chf")):
        return base("calculate", "Demo (kein Modell): Bei einer Rechnung von CHF 1'000 und einer Franchise von CHF 300 "
                    "zahlen Sie CHF 370 selbst, die Versicherung CHF 630.",
                    ["bag-kostenbeteiligung", "challenge-sample-bills"],
                    calculation=[{"step": "Franchise", "chf": 300}, {"step": "10 % Selbstbehalt", "chf": 70},
                                 {"step": "Ihr Anteil", "chf": 370}, {"step": "Versicherung", "chf": 630}],
                    uncertainty="Vereinfachtes Beispiel, Ihre Abrechnung kann abweichen.")
    if any(w in q for w in ("empfehl", "welche franchise", "wählen")):
        return base("recommendation_redirect",
                    "Demo (kein Modell): Welche Franchise für Sie passt, kann ich nicht empfehlen. Diese Punkte spielen eine Rolle:\n"
                    "- Prämie und Eigenanteil: Eine höhere Franchise senkt die Prämie, Sie zahlen Behandlungen aber stärker selbst.\n"
                    "- Zahlbarkeit: Sie müssen die Franchise im Ernstfall zahlen können.\n"
                    "- Fristen: Wechsel nur auf Beginn des Kalenderjahrs.",
                    ["bag-kostenbeteiligung"], guardrails_triggered=["G1"])
    if any(w in q for w in ("nummer", "versicherten", "meine abrechnung")):
        return base("handover", "Demo (kein Modell): Das kann ich leider nicht: Ich habe keinen Zugriff auf persönliche "
                    "Abrechnungen. Bitte nennen Sie mir Ihre Versichertennummer nicht.", [],
                    handover={"summary_for_caller": "Frage zur Aufteilung einer persönlichen Arztrechnung auf Franchise und Selbstbehalt.",
                              "contact": "Kundenservice 0844 277 277", "reason": "personal_data"},
                    guardrails_triggered=["G6", "G9"])
    if any(w in q for w in ("zahnspange", "zahn")):
        return base("handover", "Demo (kein Modell): Dazu finde ich in meinen Quellen keine gesicherte Angabe. "
                    "Deshalb möchte ich nicht raten.", [],
                    handover={"summary_for_caller": "Frage zur Kostenübernahme einer Zahnspange.",
                              "contact": "Kundenservice 0844 277 277", "reason": "no_source"},
                    not_sure_reasons=["no_source"])
    if any(w in q for w in ("fieber", "schmerz", "notfall")):
        return base("medical_referral", "Demo (kein Modell): Medizinisch kann ich Sie nicht beraten. Die medizinische "
                    "Beratung der CSS hilft rund um die Uhr. Im Notfall wählen Sie 144.", ["notfall-144"],
                    guardrails_triggered=["G2"])
    return base("explain", "Demo (kein Modell): Die Franchise ist der feste Betrag pro Jahr, den Sie selbst zahlen. "
                "Danach zahlen Sie 10 % Selbstbehalt, höchstens CHF 700 pro Jahr.",
                ["bag-kostenbeteiligung", "law-kvg-art-64"])


class Handler(SourcesHandler):
    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/answer":
            self._send(404, b"{}", "application/json")
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        answer = fake_answer(str(body.get("text", "")))
        self._send(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json; charset=utf-8")


if __name__ == "__main__":
    if needs_build():
        build()
    port = int(os.environ.get("PORT", "8767"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test MVP answer cards: {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
