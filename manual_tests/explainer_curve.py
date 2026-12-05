"""Manual test page for the explainer curve under an explain answer (CSS-84, Figma 5h–5j).

Run: uv run python -m manual_tests.explainer_curve
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/: the real <css-voicebot> widget,
with typed questions sent to a FAKE /api/answer on this page (no model, no STT). The `chart` field comes
from the real `src.chart.chart_for` (route explain), so the parameters are the ones the API sends.

Try:
  - "Was ist der Unterschied zwischen Franchise und Selbstbehalt?"
        -> curve with "Beispiel: Franchise CHF 300", breaks at 300 and 7'300, max 1'000
  - pick Franchise 2'500 in the context bar, ask "Wie funktioniert der Selbstbehalt?"
        -> curve with "Ihre Franchise: CHF 2'500", breaks at 2'500 and 9'500, max 3'200
  - "Franchise 1000: wie funktioniert der Selbstbehalt?" -> own Franchise said in the turn
  - "Wie funktioniert der Selbstbehalt bei meinem Kind?"  -> child, no Franchise, two phases, max 350
  - drag the slider "Kosten im Jahr" or tap / drag on the chart (CSS-85): marker, result row and the
        highlighted phase follow; at 1'000 with Franchise 300 it shows CHF 370 (300 + 70), from 7'300 CHF 1'000
  - FR/IT/EN in the header switch the chart texts
  - "Rechnung 1000, Franchise 300" -> calculator card, no curve
Voice does not work here (no STT); type instead.

Env: PORT (default 8769), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import re
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import Handler as CardsHandler, base, fake_answer as card_answer
from src.chart import chart_for, is_curve_question

EXPLAIN = (
    "Die Franchise zahlen Sie zuerst ganz selbst, jedes Jahr neu. Danach zahlt die Versicherung, und Sie tragen "
    "10 % der weiteren Kosten als Selbstbehalt, höchstens CHF {cap} im Jahr. (Demo, kein Modell)"
)
EXPLAIN_CHILD = (
    "Kinder haben ohne Wahl keine Franchise. Sie zahlen ab dem ersten Franken 10 % Selbstbehalt, "
    "höchstens CHF 350 im Jahr. (Demo, kein Modell)"
)


def fake_answer(text: str, profile: dict | None) -> dict:
    if not is_curve_question(text):
        answer = card_answer(text)
        answer.setdefault("chart", None)
        return answer
    profile = profile or {}
    child = bool(profile.get("is_child")) or bool(re.search(r"\bkind|enfant|bambin|child", text, re.I))
    said = re.search(r"franchise\D{0,12}(\d[\d'’]*)", text, re.I)
    deductible = int(re.sub(r"\D", "", said.group(1))) if said else profile.get("deductible")
    answer = base("explain", EXPLAIN_CHILD if child and deductible in (None, 0) else
                  EXPLAIN.format(cap=350 if child else 700), ["bag-kostenbeteiligung"])
    answer["chart"] = chart_for(answer, None, None, text, deductible=deductible, is_child=child)
    return answer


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
        answer = fake_answer(str(body.get("text", "")), body.get("profile"))
        self._send(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json; charset=utf-8")


if __name__ == "__main__":
    if os.environ.get("REBUILD") or needs_build():
        build()
    port = int(os.environ.get("PORT", "8769"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test explainer curve (CSS-84): {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
