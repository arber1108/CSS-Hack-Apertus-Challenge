"""Manual test page for the handover summary card (CSS-163): case facts, Kopieren, Drucken, contact line.

Run: uv run python -m manual_tests.handover_summary
Builds the widget if needed and opens http://127.0.0.1:<PORT>/#assistant: the real <css-voicebot> widget with a
FAKE /api/answer (no model, no gateway). The facts come from the real Python code
(src/handover_summary.py), with the Lea case: Franchise 2500 (context bar), bill 1200 said earlier.

Try:
  - type "Kann ich meine Rechnung einreichen?" (or anything): handover card with the facts
    Franchise 2500, Rechnung 1200, Aufteilung selbst 1200 / Versicherung 0
  - "Kopieren": the button says "Kopiert" for 2 s; paste somewhere to see the text
  - "Drucken": the print preview shows only the summary
  - "upset": a contact offer on an explain answer (G15), the card without facts
Contact line by the browser clock (Europe/Zurich): Mon–Fri 8–18 phone first, otherwise myCSS first.
To see the other order, open the page with a fixed time (this test page only, it replaces Date):
  http://127.0.0.1:<PORT>/?at=2026-12-08T09:00:00Z#assistant   (Tuesday 10:00 in Zurich: phone first)
  http://127.0.0.1:<PORT>/?at=2026-12-05T20:00:00Z#assistant   (Saturday 21:00: myCSS first)
Nothing is sent anywhere (no live handover).

Env: PORT (default 8774), REBUILD=1 to force a widget build, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import base
from manual_tests.sources import WIDGET_DIR
from manual_tests.sources import Handler as SourcesHandler
from src.handover_summary import case_facts
from src.profile import Profile

# Test page only: with ?at=<ISO time> the page's Date starts at that time (the widget reads the clock).
FIXED_CLOCK = """<script>
(() => {
  const at = new URLSearchParams(location.search).get('at');
  if (!at || isNaN(Date.parse(at))) return;
  const offset = Date.parse(at) - Date.now();
  const Real = Date;
  class Fixed extends Real {
    constructor(...a) { super(...(a.length ? a : [Real.now() + offset])); }
    static now() { return Real.now() + offset; }
  }
  window.Date = Fixed;
})();
</script>"""

LEA_HISTORY = [{"role": "user", "content": "Ich habe eine Rechnung über 1200 Franken bekommen."},
               {"role": "assistant", "content": "Bei einer Franchise von 2500 zahlen Sie die Rechnung selbst."}]


def fake_answer(text: str) -> dict:
    if "upset" in text.lower():
        return base("explain", "Demo (kein Modell): Das tut mir leid. Die Franchise ist der feste Betrag pro Jahr. "
                    "Wenn Sie lieber mit einer Person sprechen: Kundenservice 0844 277 277.",
                    ["bag-kostenbeteiligung"],
                    handover={"summary_for_caller": "Ich habe eine Frage zur Kostenbeteiligung in der Grundversicherung, "
                              "die mir der CSS-Assistent nicht ausreichend erklären konnte.",
                              "contact": "Kundenservice 0844 277 277", "reason": "upset", "facts": []})
    answer = base("handover", "Demo (kein Modell): Ob und wie Ihre eigene Rechnung bezahlt wird, kann nur der "
                  "Kundenservice prüfen.", ["css-kontakt-medizinischer-rat"],
                  handover={"summary_for_caller": "Ich habe eine Frage zum Stand einer meiner Rechnungen oder Rückerstattungen.",
                            "contact": "Kundenservice 0844 277 277", "reason": "own_bill"},
                  guardrails_triggered=["G9"])
    answer["handover"]["facts"] = case_facts(answer, text=text, history=LEA_HISTORY, profile=Profile(deductible=2500))
    return answer


class Handler(SourcesHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path.split("?", 1)[0] in ("/", "/index.html"):
            page = (WIDGET_DIR / "index.html").read_text(encoding="utf-8")
            page = page.replace("<head>", "<head>" + FIXED_CLOCK, 1)
            self._send(200, page.encode(), "text/html; charset=utf-8")
            return
        super().do_GET()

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
    port = int(os.environ.get("PORT", "8774"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test handover summary (CSS-163): {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
