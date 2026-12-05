"""Manual test page for the stacked bar under a calculated bill (CSS-83 + CSS-87, chart `split`, stage-2 §6.1).

Run: uv run python -m manual_tests.chart_split
Builds the widget if needed (npm) and opens http://127.0.0.1:<PORT>/: the real <css-voicebot> widget,
with typed questions sent to a FAKE /api/answer on this page (no model, no STT). Amounts come from the
real calculator (`src.calculator.calculate`), the real hospital rules (`src.hospital`) and the real chart
builder (`src.chart.split_chart`).

Try (type it):
  - "Rechnung 800, Franchise 300"            -> 300 / 50 / 450, the bar only, no table (CSS-109), note under it
  - "Rechnung 150, Franchise 300"            -> all Franchise, insurance pays nothing (one segment)
  - "Rechnung 5000, Franchise 2500"          -> Franchise + Selbstbehalt + insurance
  - "Rechnung 12000, Franchise 300"          -> Selbstbehalt hits the cap of 700
  - "Rechnung 800, Franchise 300, schon 300" -> Franchise already used: only Selbstbehalt + insurance
  - "Kind Rechnung 900, Franchise 0"         -> child, cap 350
  - "5 Tage im Spital, Rechnung 8000, Franchise 300"            -> Spitalbeitrag 4 × 15 = 60 as its own block
  - "Ich bin 22 und studiere, 3 Tage im Spital, Rechnung 4000, Franchise 300" -> Spitalbeitrag entfällt
  - anything else                             -> plain clarify answer, NO bar
CSS-87: drag "Rechnungsbetrag" (and "Spitaltage") under the bar: segments, legend and "Sie zahlen selbst"
follow; the Franchise stays fixed.
Language buttons FR/IT/EN switch the bar labels (the fake answer text stays German).

Env: PORT (default 8769), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import re
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import Handler as CardsHandler, base
from src.calculator import calculate
from src.chart import split_chart
from src.hospital import hospital_days, hospital_exempt


def _amount(pattern: str, q: str) -> str | None:
    m = re.search(pattern + r"\D{0,12}([\d']+)", q)
    return m.group(1).replace("'", "") if m else None


def fake_answer(text: str) -> dict:
    q = text.lower()
    bill, deductible = _amount(r"rechnung", q), _amount(r"franchise", q)
    if bill is None or deductible is None:
        return base("clarify", "Wie hoch ist die Rechnung, und welche Franchise haben Sie?", [],
                    clarify_kind="amounts", chart=None)
    used = _amount(r"schon", q) or "0"
    child = "kind" in q
    days = hospital_days(text)
    exempt = hospital_exempt([text]) if days is not None and not child else None
    try:
        calc = calculate(bill, deductible, deductible_used=used, is_child=child, hospital_days=days,
                         hospital_exempt=exempt).as_dict()
    except ValueError as e:
        return base("clarify", str(e), [], clarify_kind="invalid_franchise", chart=None)
    rows = [
        {"step": "Franchise", "chf": float(calc["deductible_part"])},
        {"step": "10 % Selbstbehalt", "chf": float(calc["copay_part"])},
        {"step": "Ihr Anteil", "chf": float(calc["insured_pays"])},
        {"step": "Versicherung", "chf": float(calc["insurer_pays"])},
    ]
    if "hospital_contribution" in calc:
        rows.insert(2, {"step": "Spitalbeitrag", "chf": float(calc["hospital_contribution"])})
    return base("calculate", f"Von dieser Rechnung zahlen Sie CHF {calc['insured_pays']} selbst.",
                ["bag-kostenbeteiligung"], calculation=rows, uncertainty="Vereinfachtes Beispiel.",
                chart=split_chart(calc, deductible, child))


class Handler(CardsHandler):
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
    port = int(os.environ.get("PORT", "8769"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test split bar (CSS-83/87): {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
