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

More scenarios (CSS-87), all behind the same two routes, never a new route:

- `split` + year keys: a calculated bill when the caller named what they already paid this year
  («I already had 2 doctor visits»). The split card then also shows the year bar: the Franchise filling
  up and the Selbstbehalt up to the annual maximum, before and with this bill.
- `jahr` (year bar, route `explain`): «How much can I pay at most?». A bar up to the annual maximum
  (Franchise + Selbstbehalt cap), with a marker where the caller stands when the context bar says what
  they paid. Not for insurance models, 40 % medicines, the hospital contribution, families, premiums, or a
  question that states its own amount (the caller may state a wrong maximum: the chart must not seem to confirm it).
- `alter` (route `explain`): children and adults both named. Two explainer curves for the age groups
  with the ordinary Franchise only (300 adults, 0 children, fixed by law): age groups, never Franchises
  the caller could choose between (G1).
- `mutterschaft` (route `explain`): pregnancy or maternity and costs. A timeline of when cost sharing
  stops: until 31.12.2026 from week 13, from 1.1.2027 from the first day, until 8 weeks after birth;
  maternity services (check-ups, birth) are always free (KVG Art. 64 para. 7, bag-mutterschaft).

On `explain` the order is: maternity, age groups, maximum, curve. Decline, clarify, handover and medical
routes never get a chart. Format and examples: docs/stage-2-answer-and-speech.md §6.1.
"""

from __future__ import annotations

import re
from decimal import Decimal

from src.calculator import (COPAY_CAP_ADULT, COPAY_CAP_CHILD, COPAY_RATE, DEDUCTIBLES_ADULT, DEDUCTIBLES_CHILD,
                            ORDINARY_DEDUCTIBLE_ADULT, ORDINARY_DEDUCTIBLE_CHILD, year_status)
from src.guardrails import all_numbers

# Maternity (KVG Art. 64 para. 7, bag-mutterschaft, bag-kostenbeteiligung): for general treatments no
# cost sharing from week 13 of pregnancy (treatments until 31.12.2026) or from the first day (treatments
# from 1.1.2027, no retroactive effect) until 8 weeks (56 days) after birth. Maternity services
# (check-ups, ultrasound, birth, breastfeeding advice) are always free.
MATERNITY_FREE_FROM_WEEK_OLD = 13
MATERNITY_FREE_FROM_WEEK_NEW = 1
MATERNITY_NEW_RULE_YEAR = 2027
MATERNITY_WEEKS_AFTER_BIRTH = 8
MATERNITY_BIRTH_WEEK = 40  # a typical birth, only to draw the timeline; the widget labels it «Geburt»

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


# CSS-87 «How much can I pay at most?»: a maximum word and a how-much word.
_MAX_CUE = re.compile(
    r"maximal\w*|maximum|höchstens|hoechstens|am meisten|schlimmsten ?fall\w*|im schlimmsten|au maximum|au plus"
    r"|maximale?|al massimo|al più|al piu|massimo|at most|at the most|worst case",
    re.I,
)
_HOW_MUCH = re.compile(
    r"wie ?viel|wie ?viu|wievill|wie hoch|combien|quel est le maximum|quanto|qual è il massimo|how much|how high",
    re.I,
)
# Out of the year bar's scope: other caps or costs outside Franchise + Selbstbehalt (models, 40 %
# medicines, hospital contribution), families (KVV Art. 93 para. 3), dental care.
_MAX_OUT_OF_SCOPE = re.compile(
    r"modell|model|multimed|hmo|telmed|hausarzt|médecin de famille|medico di famiglia|medikament|arzneimittel"
    r"|médicament|medicament|farmac|medicin|drug|prozent|%|spital|hôpital|hopital|ospedal|hospital|zusammen|famil"
    r"|mehrere kinder|zwei kinder|drei kinder|beide kinder|plusieurs enfants|deux enfants|trois enfants"
    r"|più figli|due figli|tre figli|several children|two children|three children|zahnarzt|\\bzahn|dentist|dentaire"
    r"|dentista|dental",
    re.I,
)
_MATERNITY = re.compile(
    r"schwanger\w*|mutterschaft\w*|\bgeburt\b|niederkunft|wochenbett|enceinte|grossesse|maternit[ée]\w*|accouchement"
    r"|incinta|gravidanza|maternità|maternita|\bparto\b|pregnan\w*|maternity|childbirth|giving birth",
    re.I,
)
_COST_CUE = re.compile(
    r"zahl|kost|franchi|selbstbehalt|beteilig|quote-part|aliquota|partecipazione|pay|cost|coût|cout|frais|pai[ey]"
    r"|pag|deductible|co-?pay",
    re.I,
)
# Premiums are not cost sharing: none of the new charts shows them, so a premium question gets none.
_PREMIUM = re.compile(r"prämie|praemie|\bprime|premio|premi\b|premium", re.I)
_HOSPITAL = re.compile(r"spital|hôpital|hopital|ospedal|hospital", re.I)
_CHILD = re.compile(r"\bkind\w*|\bchind\w*|enfant\w*|bambin\w*|\bfigli\w*|\bchild\w*|\bkids?\b", re.I)
_ADULT = re.compile(r"erwachsen\w*|\badult\w*|\bgrown-?ups?\b", re.I)


def is_curve_question(text: str) -> bool:
    """A question about how the cost sharing works: both concepts named, or one plus an explain cue."""
    franchise, copay = bool(_FRANCHISE.search(text)), bool(_COPAY.search(text))
    return (franchise and copay) or ((franchise or copay) and bool(_EXPLAIN_CUE.search(text)))


def _about_premium(text: str) -> bool:
    """A premium question that names no cost-sharing word."""
    return bool(_PREMIUM.search(text)) and not (_FRANCHISE.search(text) or _COPAY.search(text))


def is_maternity_question(text: str) -> bool:
    """Pregnancy or maternity and what it costs (CSS-87 timeline)."""
    return bool(_MATERNITY.search(text)) and bool(_COST_CUE.search(text)) and not _about_premium(text)


def is_age_question(text: str) -> bool:
    """Children and adults both named, about cost sharing (CSS-87 age-group curves).

    Not about the hospital contribution («Kinder und junge Erwachsene in Ausbildung») or premiums: the
    curves show Franchise and Selbstbehalt only.
    """
    franchise, copay = bool(_FRANCHISE.search(text)), bool(_COPAY.search(text))
    about_costs = franchise or copay or bool(_EXPLAIN_CUE.search(text)) or bool(_COST_CUE.search(text))
    return (bool(_CHILD.search(text)) and bool(_ADULT.search(text)) and about_costs
            and not _HOSPITAL.search(text) and not _about_premium(text))


def is_max_question(text: str, own_franchise: int | None = None) -> bool:
    """«How much can I pay at most (in a year)?» (CSS-87 year bar).

    Not when the question names a model, medicines, a hospital stay, several children or a family, nor
    when it states an amount other than the caller's Franchise: «Der Selbstbehalt ist maximal 1000,
    richtig?» must not get a bar that seems to confirm CHF 1'000.
    """
    if not (_MAX_CUE.search(text) and _HOW_MUCH.search(text)) or _MAX_OUT_OF_SCOPE.search(text) \
            or _PREMIUM.search(text):
        return False
    allowed = {Decimal(own_franchise)} if own_franchise is not None else set()
    return all_numbers(text) <= allowed


def _num(value: Decimal | str) -> int | float:
    d = Decimal(str(value))
    return int(d) if d == d.to_integral_value() else float(d)


def split_chart(calc: dict, deductible: Decimal | int | str, is_child: bool = False,
                deductible_used: Decimal | int | float | str | None = None,
                copay_used: Decimal | int | float | str | None = None) -> dict:
    """Stacked bar for one calculated bill, from the calculator result (`CostSplit.as_dict()`).

    The `*_vorher` values and `satz` let the widget's sliders recompute the bar for another bill
    amount (or other hospital days) with the calculator's formula (CSS-87); the Franchise stays fixed.
    A hospital stay adds `spitalbeitrag` and its inputs (CSS-87). `deductible_used` / `copay_used`
    (the calculator inputs, what earlier bills cost this year) add the year bar keys (CSS-87).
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
    if deductible_used or copay_used:
        # CSS-87 «several bills in a year»: the caller said what earlier bills already cost them, so the
        # card also shows the year bar. What was paid before is the calculator's input, the rest its result.
        year = year_status(deductible, is_child=is_child)
        before = (Decimal(str(deductible_used or 0)), Decimal(str(copay_used or 0)))
        chart |= {
            "franchise_bisher": _num(before[0]),
            "selbstbehalt_bisher": _num(before[1]),
            "jahr_bisher": _num(sum(before)),
            "jahr_rechnung": _num(Decimal(calc["deductible_part"]) + Decimal(calc["copay_part"])),
            "max_selbst_bezahlt": _num(year.annual_max),
            "jahr_offen": _num(Decimal(calc["deductible_remaining"]) + Decimal(calc["copay_cap_remaining"])),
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


def year_chart(deductible: Decimal | int | None = None, is_child: bool = False,
               paid: Decimal | int | float | None = None) -> dict:
    """Year bar «How much can I pay at most?» (CSS-87), from the calculator's `year_status`.

    `deductible=None` gives the ordinary Franchise as an example (and ignores `paid`, which belongs to
    the caller's own Franchise). `paid`: everything paid this year (context bar), None when not known.
    """
    example = deductible is None
    franchise = (ORDINARY_DEDUCTIBLE_CHILD if is_child else ORDINARY_DEDUCTIBLE_ADULT) if example else Decimal(deductible)
    year = year_status(franchise, None if example else paid, is_child)

    def opt(value: Decimal | None) -> int | float | None:
        return None if value is None else _num(value)

    return {
        "type": "jahr",
        "franchise": _num(year.deductible),
        "max_selbstbehalt": _num(year.copay_cap),
        "max_selbst_bezahlt": _num(year.annual_max),
        "franchise_bisher": opt(year.deductible_used),
        "selbstbehalt_bisher": opt(year.copay_used),
        "bisher_bezahlt": opt(year.paid),
        "noch_offen": opt(year.remaining),
        "beispiel": example,
        "kind": is_child,
    }


def age_chart() -> dict:
    """Two explainer curves for the age groups (CSS-87), with the ordinary Franchise of each group only.

    Not the caller's own Franchise and never a selectable one: the chart explains the law for adults
    and children, it does not set Franchises side by side (G1).
    """
    adult, child = curve_chart(None, False), curve_chart(None, True)
    return {
        "type": "alter",
        "satz": adult["satz"],
        "erwachsene_franchise": adult["franchise"],
        "erwachsene_max_selbstbehalt": adult["max_selbstbehalt"],
        "erwachsene_kosten_bis_max": adult["kosten_bis_max"],
        "erwachsene_max": adult["max_selbst_bezahlt"],
        "kinder_franchise": child["franchise"],
        "kinder_max_selbstbehalt": child["max_selbstbehalt"],
        "kinder_kosten_bis_max": child["kosten_bis_max"],
        "kinder_max": child["max_selbst_bezahlt"],
        "beispiel": True,
    }


def maternity_chart() -> dict:
    """Timeline of when cost sharing stops in pregnancy (CSS-87): the rule until 2026 and from 2027."""
    return {
        "type": "mutterschaft",
        "befreit_ab_woche_bisher": MATERNITY_FREE_FROM_WEEK_OLD,
        "befreit_ab_woche_neu": MATERNITY_FREE_FROM_WEEK_NEW,
        "neue_regel_ab_jahr": MATERNITY_NEW_RULE_YEAR,
        "wochen_nach_geburt": MATERNITY_WEEKS_AFTER_BIRTH,
        "geburt_woche": MATERNITY_BIRTH_WEEK,
    }


def chart_for(answer: dict, calc: dict | None, calc_args: dict | None, text: str,
              deductible: int | None = None, is_child: bool = False,
              paid: Decimal | int | float | None = None) -> dict | None:
    """The chart for a final, checked answer, or None. The route of the answer decides, not the model.

    `deductible`/`is_child`: the caller's own Franchise (this turn or the context bar) for the curve and
    the year bar; `paid`: what the context bar says was paid this year for that Franchise (year bar).
    """
    route_ = answer.get("route")
    if route_ == "calculate" and calc and "error" not in calc and calc_args:
        return split_chart(calc, calc_args["deductible"], bool(calc_args.get("is_child")),
                           calc_args.get("deductible_used"), calc_args.get("copay_used"))
    if route_ != "explain":
        return None
    if is_maternity_question(text):
        return maternity_chart()
    if is_age_question(text):
        return age_chart()
    if is_max_question(text, deductible):
        try:
            return year_chart(deductible, is_child, paid)
        except ValueError:
            return year_chart(None, is_child)
    if is_curve_question(text):
        try:
            return curve_chart(deductible, is_child)
        except ValueError:
            return curve_chart(None, is_child)
    return None


__all__ = ["age_chart", "chart_for", "curve_chart", "is_age_question", "is_curve_question", "is_max_question",
           "is_maternity_question", "maternity_chart", "split_chart", "year_chart"]
