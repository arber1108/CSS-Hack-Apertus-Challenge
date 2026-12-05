"""Manual test page for the context bar at the top of the chat (CSS-71).

Run: uv run python -m manual_tests.context_bar
Opens http://127.0.0.1:<PORT>/ with the real <css-voicebot> widget against a FAKE /api/answer (no model,
no gateway). The fake reads the `profile` the widget sends and calculates with the real calculator
(src/calculator.py), so you see at once whether the bar's values arrive.

Check by hand:
  1. Accept the banner: below the header one chip appears: "Franchise –" (CSS-110; a child shows
     "Franchise 100 · Kind"). Escape in the open card closes it and focuses the chip.
  2. Tap "Franchise": a card opens with Erwachsen / Kind bis 18, Franchise tiles (Kind: 0 to 600), the note that
     the Selbstbehalt is fixed (10 %, max. 700 / 350). Pick 2'500: a ring (paid of Franchise + cap) and a slider
     "schon selbst bezahlt" (0 to 3'200) appear; the ring fills blue (Franchise), then orange (Selbstbehalt).
  3. Type "Rechnung 800, was zahle ich?": the table uses the bar's Franchise and paid amount; the bubble
     shows which profile arrived. Without a Franchise in the bar the bot asks for it (clarify).
  4. Type "Meine Franchise ist 300, davon schon 200 bezahlt. Rechnung 1000?": the caller's words win,
     and the Franchise chip shows 300 (read before sending, CSS-112) (card: 200 paid), glows green and a green note "Aus dem Gespräch übernommen" appears.
  5. CSS-112/135/136, the bar fills from the chat only when the caller states their own Franchise:
     "Soll ich die Franchise 2500 nehmen?" and "was wäre wenn ich Franchise 500 hätte": no change.
     Bar adult 300, "Franchise 400": no change (400 exists only for children); "Mein Kind hat Franchise 100":
     switches to child 100. Bar 300, "Ich habe eigentlich 1500": switches to 1'500 and this answer uses it.
     Empty bar, "Rechnung 800, was zahle ich?" (bot asks for the Franchise), then "CHF 500": the bar shows 500.
  6. Reload the page: the bar is empty again (nothing stored).

Env: PORT (default 8770), REBUILD=1, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import re
import webbrowser
from http.server import ThreadingHTTPServer

from manual_tests.chat_widget import build, needs_build
from manual_tests.mvp_cards import Handler as CardsHandler
from manual_tests.mvp_cards import base, fake_answer
from src.answer import calculation_table, latest_franchise
from src.calculator import run_tool
from src.profile import from_request


def answer_with_profile(text: str, raw_profile: dict | None) -> dict:
    q = text.lower()
    if not any(w in q for w in ("rechnung", "zahle", "chf")):
        return fake_answer(text)
    try:
        profile = from_request(raw_profile)
    except ValueError as error:
        return base("explain", f"Demo: profile abgelehnt ({error}).", [])
    numbers = [int(n.replace("'", "")) for n in re.findall(r"\d[\d']*", text)]
    said = latest_franchise([text])
    franchise = said if said is not None else (profile.deductible if profile else None)
    bills = [n for n in numbers if n != said and n >= 50]
    bill = bills[-1] if bills else 1000
    received = f"Erhalten: profile={json.dumps(raw_profile)}"
    if franchise is None:
        return {**base("clarify", f"Demo: Wie hoch ist Ihre Franchise? ({received})", []), "clarify_kind": "franchise_missing"}
    args = {"bill": bill, "deductible": franchise}
    if profile and said is None:
        args |= {"deductible_used": str(profile.deductible_used), "copay_used": str(profile.copay_used),
                 "is_child": profile.is_child}
    calc = run_tool(args)
    if "error" in calc:
        return base("explain", f"Demo: Rechner-Fehler {calc['error']} ({received})", [])
    return base("calculate", f"Demo (kein Modell): Rechnung CHF {bill}, Franchise CHF {franchise}"
                f"{' (aus der Leiste)' if said is None else ' (von Ihnen gesagt)'}. {received}",
                ["bag-kostenbeteiligung"], calculation=calculation_table(calc, "de"),
                uncertainty="Vereinfachtes Beispiel, Ihre Abrechnung kann abweichen.")


class Handler(CardsHandler):
    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/answer":
            self._send(404, b"{}", "application/json")
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        answer = answer_with_profile(str(body.get("text", "")), body.get("profile"))
        self._send(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json; charset=utf-8")


if __name__ == "__main__":
    if needs_build():
        build()
    port = int(os.environ.get("PORT", "8770"))
    url = f"http://127.0.0.1:{port}/"
    print(f"Manual test context bar (CSS-71): {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
