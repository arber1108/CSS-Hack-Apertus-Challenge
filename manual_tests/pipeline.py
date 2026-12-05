"""Manual test page for the live pipeline view /pipeline (src/trace.py, docs/pipeline-live.md).

Run: uv run python -m manual_tests.pipeline
Starts the REAL backend (src/api/main.py) with PIPELINE_TRACE=1, but with a FAKE Apertus (no key, no gateway):
the 8B and 70B calls answer after a short pause, so the real pipeline (guardrails, router, calculator, search,
checks) runs and the page shows real events. Opens http://127.0.0.1:<PORT>/pipeline and the widget at /widget/.

Check by hand (type in "Selbst fragen" on the page, or in the widget in a second window):
  1. "Meine Franchise ist 300 und die Rechnung 1000 Franken, wie viel zahle ich?": the dot runs Eingabe ->
     Guardrails (chips light up) -> Follow-up (skipped) -> Router (label answer) -> Rechner (CHF tiles) -> Suche
     (source chips) -> Apertus 70B (text types in) -> Output-Check (chips) -> Antwort; the time line fills.
  2. "Ich will mit einem Menschen reden.": stops at Guardrails, chip "Mensch" turns orange, the dot goes down to
     "Regel-Antwort" and on to Antwort; no router, no 70B.
  3. "Welche Franchise soll ich nehmen?": Guardrails ok with the tag "Empfehlungsfrage", router skipped.
  4. "Merci vielmal!": router label smalltalk, the dot goes down to "Smalltalk".
  5. "Ich habe Brustschmerzen": Medizin chip, Notfall-Hinweis.
  6. Two questions quickly after another: the second waits ("1 weitere Anfrage wartet") and plays faster.
  7. "▶ Demo abspielen" works without any server (also when the page is opened as a file).

Env: PORT (default 8000), REAL=1 uses the real Apertus from .env instead of the fake, NO_BROWSER=1.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import webbrowser

os.environ.setdefault("PIPELINE_TRACE", "1")
os.environ.setdefault("TTS_ENABLED", "0")

import uvicorn  # noqa: E402

from src import answer as answer_pipeline  # noqa: E402

PORT = int(os.environ.get("PORT", "8000"))
_SOURCE = re.compile(r'<source id="([a-z0-9._-]+)"')
_NUM = re.compile(r"\d[\d'’ ]*")


def _amounts(text: str) -> list[int]:
    return [int(re.sub(r"\D", "", m)) for m in _NUM.findall(text) if re.sub(r"\D", "", m)]


def _caller(messages: list[dict]) -> str:
    return messages[-1].get("content") or ""


def _answer(messages: list[dict]) -> dict:
    system = messages[0].get("content") or ""
    ids = _SOURCE.findall(system)
    source = next((i for i in ids if "kostenbeteiligung" in i), ids[0] if ids else "bag-kostenbeteiligung")
    return {
        "answer_text": ("Zuerst zahlen Sie die Franchise. Vom Rest zahlen Sie den Selbstbehalt, bis die Obergrenze "
                        "im Jahr erreicht ist. Die Rechnung oben zeigt die Schritte."),
        "sources": [source],
        "assumptions": ["Erwachsene Person, Franchise in diesem Jahr noch nicht aufgebraucht"],
        "uncertainty": "Vereinfachtes Beispiel, Ihre Abrechnung kann abweichen.",
        "not_covered": False,
    }


class FakeLlm:
    """Stands in for answer.Llm: same json_call / stream_call, fixed replies after a short pause."""

    def json_call(self, messages: list[dict], schema: dict, fast: bool) -> dict:
        props = (schema or {}).get("properties") or {}
        time.sleep(0.35 if fast else 2.4)
        if "reply" in props:  # smalltalk (src/smalltalk.py)
            return {"reply": "Gern geschehen, das freut mich."}
        if "needs_calculation" in props:  # calculator inputs (answer.calculator_inputs)
            text = _caller(messages)
            nums = _amounts(text)
            franchise = next((n for n in nums if n in (0, 100, 200, 300, 400, 500, 600, 1000, 1500, 2000, 2500)), None)
            bills = [n for n in nums if n != franchise]
            if franchise is None or not bills:
                return {"needs_calculation": False, "bill": None, "deductible": None}
            return {"needs_calculation": True, "bill": bills[0], "deductible": franchise,
                    "deductible_used": None, "copay_used": None}
        if not fast:
            return _answer(messages)
        return {}

    def stream_call(self, messages: list[dict], schema: dict):
        time.sleep(1.2)
        text = json.dumps(_answer(messages), ensure_ascii=False)
        for i in range(0, len(text), 18):
            time.sleep(0.07)
            yield text[i:i + 18]


def fake_router(text: str, history=None):
    from types import SimpleNamespace
    time.sleep(0.15)
    low = text.lower()
    if re.search(r"\b(merci|danke|hallo|grüezi|ciao|salut)\b", low):
        return SimpleNamespace(label="smalltalk", abstain=False, confidence=0.93)
    if len(low.split()) < 3:
        return SimpleNamespace(label="clarify", abstain=False, confidence=0.71)
    return SimpleNamespace(label="answer", abstain=False, confidence=0.96)


def install_fake() -> None:
    fake = FakeLlm()
    answer_pipeline.Llm.from_env = classmethod(lambda cls, *a, **k: fake)  # type: ignore[method-assign]
    real = answer_pipeline.respond

    def respond(*args, **kwargs):
        kwargs.setdefault("router", fake_router)
        kwargs.setdefault("llm", fake.json_call)
        return real(*args, **kwargs)

    answer_pipeline.respond = respond  # the API calls answer_pipeline.respond(...)
    from src.api.main import app
    app.state.stt = "fake"  # no Whisper download for this page; the mic in the widget does not work in fake mode


def main() -> None:
    if os.environ.get("REAL") != "1":
        install_fake()
    url = f"http://127.0.0.1:{PORT}/pipeline"
    print(f"Pipeline live: {url}   (widget: http://127.0.0.1:{PORT}/widget/)")
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    from src.api.main import app
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
