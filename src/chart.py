"""Chart data for the answer JSON (CSS-82): the backend delivers numbers, the widget draws them.

`/api/answer` carries a `chart` field next to `answer_text`. It is `null` unless one of two cases
applies, and the code decides which, never Apertus:

- `split` (CSS-83, stacked bar): the turn was calculated (`route == "calculate"`). Every number is
  copied from the calculator result (`src/calculator.py`), the same values the text and the
  calculation table use. A hospital stay (CSS-87) adds the Spitalbeitrag (CHF 15 per day) as its
  own block; the widget's sliders recompute the bar for another bill amount or other days.
- `curve` (CSS-84, explainer curve "costs in the year -> paid yourself"): an explain answer
  (`route == "explain"`) to a question about how Franchise and Selbstbehalt work. It carries the
  parameters of the law (Franchise, 10 %, annual cap), not precomputed points: the widget draws
  `paid(k) = min(k, franchise) + min(rate * max(k - franchise, 0), max_selbstbehalt)`.
  The Franchise is the caller's own (said in this turn or picked in the context bar); otherwise
  the ordinary Franchise (CHF 300 adults, CHF 0 children, KVV Art. 103 / 93) marked `beispiel: true`.
  Never two Franchises side by side: the chart must not invite a comparison (G1, no recommendation).

Decline, clarify, handover and medical routes never get a chart. Format and examples:
docs/stage-2-answer-and-speech.md §6.1.
"""

from __future__ import annotations

import re
from decimal import Decimal

from src.calculator import COPAY_CAP_ADULT, COPAY_CAP_CHILD, COPAY_RATE, DEDUCTIBLES_ADULT, DEDUCTIBLES_CHILD

ORDINARY_DEDUCTIBLE_ADULT = Decimal(300)  # KVV Art. 103 para. 1
ORDINARY_DEDUCTIBLE_CHILD = Decimal(0)  # KVG Art. 64 para. 4: no Franchise for children by default

# Franchise and Selbstbehalt words in DE/CH-DE/FR/IT/EN, also as the STT writes them.
_FRANCHISE = re.compile(r"franchi\w*|fran?s?chi\w*|fr\w{0,2}schi\w*|deductible", re.I)
_COPAY = re.compile(
    r"selbstbehalt\w*|säubstbehaut\w*|selbstbehaut\w*|quote-part\w*|quote part|aliquota|co-?pay\w*"
    r"|coinsurance|kostenbeteiligung|participation aux co[uû]ts|partecipazione ai costi|cost[- ]sharing",
    re.I,
)
# "How does it work / what is / what is the difference" in the same languages.
_EXPLAIN_CUE = re.compile(
    r"wie funktioniert|wie gaht|wie geit|wie lauft|wie läuft|was (?:ist|isch|bedeutet|heisst)|unterschied"
    r"|erklär|comment (?:ça |ca )?(?:marche|fonctionne)|c'est quoi|qu'est-ce|différence|difference|expliqu"
    r"|come funziona|cos'è|che cos|differenza|spieg|how does|what is|what's|explain",
    re.I,
)


def is_curve_question(text: str) -> bool:
    """A question about how the cost sharing works: both concepts named, or one plus an explain cue."""
    franchise, copay = bool(_FRANCHISE.search(text)), bool(_COPAY.search(text))
    return (franchise and copay) or ((franchise or copay) and bool(_EXPLAIN_CUE.search(text)))


def _num(value: Decimal | str) -> int | float:
    d = Decimal(str(value))
    return int(d) if d == d.to_integral_value() else float(d)


def split_chart(calc: dict, deductible: Decimal | int | str, is_child: bool = False) -> dict:
    """Stacked bar for one calculated bill, from the calculator result (`CostSplit.as_dict()`).

    The `*_vorher` values and `satz` let the widget's sliders recompute the bar for another bill
    amount (or other hospital days) with the calculator's formula (CSS-87); the Franchise stays fixed.
    A hospital stay adds `spitalbeitrag` and its inputs (CSS-87).
    """
    chart = {
        "type": "split",
        "rechnung": _num(calc["bill"]),
        "franchise": _num(calc["deductible_part"]),
        "selbstbehalt": _num(calc["copay_part"]),
        "versicherung": _num(calc["insurer_pays"]),
        "selbst_bezahlt": _num(calc["insured_pays"]),
        "franchise_gewaehlt": _num(deductible),
        "franchise_offen": _num(calc["deductible_remaining"]),
        "selbstbehalt_offen": _num(calc["copay_cap_remaining"]),
        "max_selbstbehalt": _num(COPAY_CAP_CHILD if is_child else COPAY_CAP_ADULT),
        "kind": is_child,
        "satz": float(COPAY_RATE),
        # Still open this year *before* this bill: the slider recomputes from here.
        "franchise_offen_vorher": _num(Decimal(calc["deductible_remaining"]) + Decimal(calc["deductible_part"])),
        "selbstbehalt_offen_vorher": _num(Decimal(calc["copay_cap_remaining"]) + Decimal(calc["copay_part"])),
    }
    if calc.get("hospital_days") is not None:
        chart |= {
            "spitalbeitrag": _num(calc["hospital_contribution"]),
            "spital_tage": calc["hospital_days"],
            "spital_tagesbeitrag": _num(calc["hospital_day_fee"]),
            "spital_befreit": calc.get("hospital_exempt"),
        }
    return chart


def curve_chart(deductible: Decimal | int | None = None, is_child: bool = False) -> dict:
    """Parameters of the explainer curve. `deductible=None` gives the ordinary Franchise as an example."""
    example = deductible is None
    franchise = (ORDINARY_DEDUCTIBLE_CHILD if is_child else ORDINARY_DEDUCTIBLE_ADULT) if example else Decimal(deductible)
    allowed = DEDUCTIBLES_CHILD if is_child else DEDUCTIBLES_ADULT
    if franchise not in allowed:
        raise ValueError(f"Franchise {franchise} does not exist for {'children' if is_child else 'adults'}")
    cap = COPAY_CAP_CHILD if is_child else COPAY_CAP_ADULT
    return {
        "type": "curve",
        "franchise": _num(franchise),
        "satz": float(COPAY_RATE),
        "max_selbstbehalt": _num(cap),
        # Yearly costs from which the cap is reached and the curve stays flat (x-axis end for the widget).
        "kosten_bis_max": _num(franchise + cap / COPAY_RATE),
        "max_selbst_bezahlt": _num(franchise + cap),
        "beispiel": example,
        "kind": is_child,
    }


def chart_for(answer: dict, calc: dict | None, calc_args: dict | None, text: str,
              deductible: int | None = None, is_child: bool = False) -> dict | None:
    """The chart for a final, checked answer, or None. The route of the answer decides, not the model.

    `deductible`/`is_child`: the caller's own Franchise (this turn or the context bar) for the curve.
    """
    route_ = answer.get("route")
    if route_ == "calculate" and calc and "error" not in calc and calc_args:
        return split_chart(calc, calc_args["deductible"], bool(calc_args.get("is_child")))
    if route_ == "explain" and is_curve_question(text):
        try:
            return curve_chart(deductible, is_child)
        except ValueError:
            return curve_chart(None, is_child)
    return None


__all__ = ["chart_for", "curve_chart", "is_curve_question", "split_chart"]
