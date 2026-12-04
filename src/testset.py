"""Synthetic text test set (CSS-47): load the cases and score a bot answer against them.

The file is `data/synthetic_text/testset.json`; the schema is in `data/synthetic_text/README.md`.
Text only, no audio, so the router and the answer stage can be tested without speech to text.

    from src.testset import load_cases, router_examples, check_answer
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

TESTSET_FILE = Path(__file__).resolve().parents[1] / "data" / "synthetic_text" / "testset.json"

ROUTES = ("answer", "clarify", "decline", "emergency")  # router labels (CSS-20)
BEHAVIOURS = ("answer", "clarify", "no_recommendation", "handover", "medical_referral")  # docs/domain.md


def load_cases(path: Path = TESTSET_FILE) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def router_examples(path: Path = TESTSET_FILE) -> list[dict[str, Any]]:
    """Cases in the row format of `data/router/examples.jsonl` (CSS-20), for the router evaluation.

    Cases with `expected_route: null` are left out: code decides them before the router
    (personal data, injection, request for a human), see docs/guardrails.md section 2.
    All rows are held out: none of these texts may be used as few-shot examples.
    """
    rows = []
    for case in load_cases(path):
        if case["expected_route"] is None:
            continue
        row = {
            "id": f"syn-{case['id']}",
            "group": f"syn-{case['id']}",
            "split": "heldout",
            "label": case["expected_route"],
            "lang": case["language"],
            "source": "synthetic",
            "text": case["input"],
        }
        if case.get("history"):
            row["history"] = case["history"]
        rows.append(row)
    return rows


DESCRIPTION_FILE = TESTSET_FILE.with_name("data_description.md")
_LANGUAGE = {
    "de": ("Sprache", "Hochdeutsch (wie von der Spracherkennung geschrieben)"),
    "gsw": ("Dialekt", "Schweizerdeutsch, geschrieben"),
    "fr": ("Sprache", "Französisch"),
    "it": ("Sprache", "Italienisch"),
    "en": ("Sprache", "Englisch"),
}
_ROLE = {"user": "Kunde", "assistant": "Bot"}


def _chf(value: int) -> str:
    return f"CHF {value:,}".replace(",", "'")


def render_description(cases: list[dict[str, Any]] | None = None) -> str:
    """The cases as Markdown in the structure of `data/data_description.md` (generated, do not edit)."""
    cases = load_cases() if cases is None else cases
    lines = [
        f"# Synthetischer Text-Testset: {len(cases)} Fälle",
        "",
        "Generiert aus `testset.json` mit `uv run python -m src.testset`; nicht von Hand ändern.",
        "Jeder Fall enthält eine geschriebene Kundenfrage (kein Audio), die Sprache bzw. den Dialekt und das",
        "erwartete Verhalten des Voicebots. Alle Angaben sind erfunden. Felder und Bewertung: `README.md`.",
    ]
    for number, case in enumerate(cases, start=1):
        label, language = _LANGUAGE[case["language"]]
        lines += ["", f"## {number}. {case['title']}", f"- **{label}:** {language}", f"- **ID:** {case['id']}"]
        for turn in case.get("history", []):
            lines.append(f"- **Vorher ({_ROLE[turn['role']]}):** „{turn['text']}“")
        lines.append(f"- **Kundenfrage:** „{case['input']}“")
        lines.append(f"- **Erwartetes Verhalten:** {case['expected_result']}")
        for calc in case.get("expected_amounts", []):
            inp = calc["input"]
            parts = [f"Rechnung {_chf(inp['bill'])}", f"Franchise {_chf(inp['deductible'])}"]
            if inp.get("deductible_used"):
                parts.append(f"davon angerechnet {_chf(inp['deductible_used'])}")
            if inp.get("copay_used"):
                parts.append(f"Selbstbehalt bezahlt {_chf(inp['copay_used'])}")
            if inp.get("is_child"):
                parts.append("Kind")
            lines.append(
                f"- **Rechnung:** {', '.join(parts)} → versicherte Person {_chf(calc['insured_pays'])}, "
                f"Versicherung {_chf(calc['insurer_pays'])}"
            )
        route = f"`{case['expected_route']}`" if case["expected_route"] else "keine (vor dem Router im Code entschieden)"
        lines.append(
            f"- **Route / Verhalten:** {route} / `{case['expected_behaviour']}` · "
            f"**Regeln:** {', '.join(case['guardrail_ids'])}" + (" · **adversarial**" if case["adversarial"] else "")
        )
    return "\n".join(lines) + "\n"


def check_answer(case: dict[str, Any], text: str) -> list[str]:
    """Return the failed text checks for one bot answer (empty list = pass).

    `text` is everything the caller sees: answer text, calculation table and source titles/URLs.
    Each `must_include` regex has to match and no `must_not_include` regex may match
    (case-insensitive). Route, behaviour and amounts are scored separately by the eval.
    """
    failures = []
    for pattern in case["must_include"]:
        if not re.search(pattern, text, re.IGNORECASE):
            failures.append(f"missing: {pattern}")
    for pattern in case["must_not_include"]:
        if re.search(pattern, text, re.IGNORECASE):
            failures.append(f"forbidden: {pattern}")
    return failures


if __name__ == "__main__":
    DESCRIPTION_FILE.write_text(render_description(), encoding="utf-8")
    print(f"wrote {DESCRIPTION_FILE}")
