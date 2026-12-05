"""Manual test page for the new chart scenarios (CSS-87): year bar, age-group curves, maternity timeline.

Run: uv run python -m manual_tests.chart_scenarios
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/: the real <css-voicebot> widget,
with typed questions sent to a FAKE /api/answer on this page (no model, no STT). The `chart` field comes
from the real `src.chart.chart_for` and `src.calculator`, so the numbers are the ones the API sends.

Try (type it):
  - "Rechnung 1000, Franchise 500, schon 400 bezahlt"
        -> split bar for the bill AND, under it, "Ihr Jahr bis zum Maximum": 400 before, 190 this bill,
           CHF 610 still open up to the maximum of CHF 1'200; drag "Rechnungsbetrag": the year part follows
  - "Rechnung 800, Franchise 300"            -> split bar only (no earlier bills named), as before
  - "Wie viel muss ich im Jahr maximal selber zahlen?" in a NEW chat (empty context bar)
        -> year bar "Beispiel: Franchise CHF 300", maximum CHF 1'000, no marker
        (asked after the first question, the context bar still holds Franchise 500 and 400 paid, so the year bar
        shows those, the same values the text answer gets: never an example Franchise next to the caller's own)
  - pick Franchise 1'000 and "bereits bezahlt" 450 in the context bar, ask the same
        -> "Ihre Franchise: CHF 1'000", marker "Sie stehen hier" at 450, CHF 1'250 still open of CHF 1'700
  - "Wie hoch ist der maximale Selbstbehalt für Kinder?" -> child year bar, no Franchise zone, maximum CHF 350
  - "Der Selbstbehalt ist maximal 1000 Franken, richtig?" -> NO chart (the question states its own amount)
  - "Was ist der Unterschied bei der Franchise zwischen Kindern und Erwachsenen?"
        -> two curves: adults (solid, max 1'000) and children up to 18 (dashed, max 350), slider for both
  - "Ich bin schwanger. Muss ich Franchise und Selbstbehalt zahlen?"
        -> timeline: check-ups always free; until 31.12.2026 free from week 13; from 1.1.2027 from day 1;
           both until 8 weeks after birth
  - "Was ist der Unterschied zwischen Franchise und Selbstbehalt?" -> the explainer curve, as before
  - FR/IT/EN in the header switch the chart texts (the fake answer text stays German)
Check at 375 px width too (browser dev tools): labels must not overlap.
Voice does not work here (no STT); type instead.

Env: PORT (default 8772), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import re
import webbrowser
from decimal import Decimal
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import Handler as CardsHandler, base
from src.calculator import calculate
from src.chart import chart_for, split_chart

TEXTS = {
    "mutterschaft": ("Für Kontrollen und die Geburt zahlen Sie nie Franchise oder Selbstbehalt. Für andere Behandlungen "
                     "entfällt die Kostenbeteiligung ab der 13. Woche, ab 2027 ab dem ersten Tag. (Demo, kein Modell)"),
    "alter": ("Kinder haben ohne Wahl keine Franchise und höchstens CHF 350 Selbstbehalt im Jahr; Erwachsene zahlen "
              "zuerst die Franchise, dann 10 % bis CHF 700. (Demo, kein Modell)"),
    "jahr": ("Im Jahr zahlen Sie höchstens die Franchise plus CHF 700 Selbstbehalt; Prämie und Spitalbeitrag kommen "
             "dazu. (Demo, kein Modell)"),
    "curve": "Zuerst zahlen Sie die Franchise, danach 10 % Selbstbehalt. (Demo, kein Modell)",
}


def _amount(pattern: str, q: str) -> str | None:
    m = re.search(pattern + r"\D{0,12}([\d']+)", q)
    return m.group(1).replace("'", "") if m else None


def _calculated(text: str) -> dict | None:
    q = text.lower()
    bill, deductible = _amount(r"rechnung", q), _amount(r"franchise", q)
    if bill is None or deductible is None:
        return None
    used = _amount(r"schon", q)
    child = "kind" in q
    try:
        calc = calculate(bill, deductible, deductible_used=used or 0, is_child=child).as_dict()
    except ValueError as e:
        return base("clarify", str(e), [], clarify_kind="invalid_franchise", chart=None)
    rows = [
        {"step": "Franchise", "chf": float(calc["deductible_part"])},
        {"step": "10 % Selbstbehalt", "chf": float(calc["copay_part"])},
        {"step": "Ihr Anteil", "chf": float(calc["insured_pays"])},
        {"step": "Versicherung", "chf": float(calc["insurer_pays"])},
    ]
    return base("calculate", f"Von dieser Rechnung zahlen Sie CHF {calc['insured_pays']} selbst.",
                ["bag-kostenbeteiligung"], calculation=rows, uncertainty="Vereinfachtes Beispiel.",
                chart=split_chart(calc, deductible, child, used))


def fake_answer(text: str, profile: dict | None) -> dict:
    if (answer := _calculated(text)) is not None:
        return answer
    profile = profile or {}
    child = bool(profile.get("is_child")) or bool(re.search(r"\bkind|enfant|bambin|child", text, re.I)) \
        and not re.search(r"erwachsen|adult", text, re.I)
    said = re.search(r"franchise\D{0,12}(\d[\d'’]*)", text, re.I)
    deductible = int(re.sub(r"\D", "", said.group(1))) if said else profile.get("deductible")
    paid = Decimal(str(profile.get("paid") or 0)) if profile.get("deductible") == deductible and deductible is not None \
        else None
    explain = base("explain", "", ["bag-kostenbeteiligung"])
    chart = chart_for(explain, None, None, text, deductible=deductible, is_child=child, paid=paid)
    if chart is None:
        return base("clarify", "Möchten Sie wissen, wie Franchise und Selbstbehalt funktionieren? (Demo)", [],
                    clarify_kind="unclear", chart=None)
    sources = ["bag-mutterschaft", "law-kvg-art-64"] if chart["type"] == "mutterschaft" else ["bag-kostenbeteiligung"]
    answer = base("explain", TEXTS.get(chart["type"], TEXTS["curve"]), sources)
    answer["chart"] = chart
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
    port = int(os.environ.get("PORT", "8772"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test chart scenarios (CSS-87): {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
