"""Deterministic cost-sharing calculator for Swiss basic health insurance (OKP).

The voicebot never does arithmetic itself. Apertus extracts the inputs from the question
(bill amount, deductible, amounts already used this calendar year) and calls `calculate`
through the tool definition `CALCULATOR_TOOL`; then it explains `CostSplit.steps` in plain words.

Legal basis (see src/knowledge/law-*.md):
- KVG Art. 64: deductible (Franchise) plus 10 % of the costs above it (Selbstbehalt),
  with an annual cap; no deductible for children and half the cap.
- KVV Art. 103: ordinary deductible CHF 300 per calendar year; cap CHF 700 adults,
  CHF 350 children; the treatment date decides which year a cost counts to.
- KVV Art. 93: selectable deductibles 500-2500 (adults), 100-600 (children).
- KVV Art. 104 (CSS-87): hospital contribution CHF 15 per chargeable day (no exit day), no cap,
  not counted towards Franchise or Selbstbehalt; none for children, young adults up to 25 in
  education and maternity. Only when the caller names a hospital stay (`hospital_days`).

Impossible inputs (CSS-108): `impossible_input` names the first value that cannot be true (a
Franchise that does not exist, a Selbstbehalt above the annual cap, an own share above the bill,
a negative amount). `calculate` raises `ImpossibleInput` for it and `run_tool` returns its kind, so
the bot answers with the fixed, sourced template of src/safe_templates.py instead of calculating.

Out of scope on purpose (the bot names the source instead of calculating):
40 % co-payment on certain medicines, insurer-specific models (e.g. CSS Multimed cap CHF 400),
several children of one family.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
COPAY_RATE = Decimal("0.10")
COPAY_CAP_ADULT = Decimal("700")
COPAY_CAP_CHILD = Decimal("350")
DEDUCTIBLES_ADULT = frozenset(Decimal(v) for v in (300, 500, 1000, 1500, 2000, 2500))
DEDUCTIBLES_CHILD = frozenset(Decimal(v) for v in (0, 100, 200, 300, 400, 500, 600))
ORDINARY_DEDUCTIBLE_ADULT = Decimal(300)  # KVV Art. 103 para. 1
ORDINARY_DEDUCTIBLE_CHILD = Decimal(0)  # KVG Art. 64 para. 4: no Franchise for children by default
HOSPITAL_DAY_FEE = Decimal("15")  # KVV Art. 104 para. 1
MAX_HOSPITAL_DAYS = 366  # one calendar year; more is a typo, not a stay
# Why no hospital contribution is due (KVV Art. 104 para. 2), as the chart JSON and the API spell it.
HOSPITAL_EXEMPT = ("kind", "ausbildung", "mutterschaft")
_EXEMPT_STEP = {
    "kind": "Kinder bis 18 Jahre bezahlen ihn nicht",
    "ausbildung": "junge Erwachsene bis 25 Jahre in Ausbildung bezahlen ihn nicht",
    "mutterschaft": "für Mutterschaftsleistungen wird er nicht erhoben",
}


@dataclass(frozen=True)
class CostSplit:
    """How one bill is split between the insured person and the insurer."""

    bill: Decimal
    deductible_part: Decimal  # paid from the deductible on this bill
    copay_part: Decimal  # 10 % co-payment on this bill, after the cap
    insured_pays: Decimal  # deductible_part + copay_part
    insurer_pays: Decimal  # bill - insured_pays
    deductible_remaining: Decimal  # still open this calendar year after this bill
    copay_cap_remaining: Decimal  # still open this calendar year after this bill
    steps: list[str] = field(default_factory=list)  # plain-German steps for the LLM
    # Hospital stay (CSS-87): None when the caller named none. Part of insured_pays, not of the
    # Franchise or the Selbstbehalt.
    hospital_days: int | None = None  # chargeable days (without the exit day)
    hospital_contribution: Decimal | None = None
    hospital_exempt: str | None = None  # one of HOSPITAL_EXEMPT, or None

    def as_dict(self) -> dict:
        """JSON-friendly result for the tool call (amounts as strings, no float rounding)."""
        return {
            "bill": str(self.bill),
            "deductible_part": str(self.deductible_part),
            "copay_part": str(self.copay_part),
            "insured_pays": str(self.insured_pays),
            "insurer_pays": str(self.insurer_pays),
            "deductible_remaining": str(self.deductible_remaining),
            "copay_cap_remaining": str(self.copay_cap_remaining),
            "steps": list(self.steps),
        } | ({} if self.hospital_days is None else {
            "hospital_days": self.hospital_days,
            "hospital_day_fee": str(HOSPITAL_DAY_FEE.quantize(CENT)),
            "hospital_contribution": str(self.hospital_contribution),
            "hospital_exempt": self.hospital_exempt,
        })


@dataclass(frozen=True)
class Impossible:
    """One input that cannot be true (CSS-108). `kind` picks the template in src/safe_templates.py."""

    kind: str  # "invalid_franchise" | "deductible_over_franchise" | "copay_over_cap" | "share_over_bill" | "negative_amount"
    value: Decimal  # the amount the caller gave
    limit: Decimal | None = None  # the Franchise, the cap or the bill it breaks
    is_child: bool = False

    def as_dict(self) -> dict:
        return {"kind": self.kind, "value": str(self.value), "limit": None if self.limit is None else str(self.limit),
                "is_child": self.is_child}


class ImpossibleInput(ValueError):
    """A ValueError that says which input is impossible, so the bot can explain it kindly."""

    def __init__(self, message: str, impossible: Impossible):
        super().__init__(message)
        self.impossible = impossible


def _decimal(value: Decimal | float | int | str | None, name: str) -> Decimal | None:
    if value is None:
        return None
    try:
        amount = Decimal(str(value))
    except Exception as error:  # noqa: BLE001 - any parse error is a bad input
        raise ValueError(f"{name} ist kein Betrag: {value!r}") from error
    if not amount.is_finite():
        raise ValueError(f"{name} ist kein Betrag: {value!r}")
    return amount


def impossible_input(
    *,
    bill: Decimal | float | int | str | None = None,
    deductible: Decimal | float | int | str | None = None,
    deductible_used: Decimal | float | int | str | None = None,
    copay_used: Decimal | float | int | str | None = None,
    own_share: Decimal | float | int | str | None = None,
    is_child: bool = False,
) -> Impossible | None:
    """The first value that cannot be true under KVG Art. 64 / KVV Art. 93 and 103, or None.

    Order: negative amounts, Franchise, Franchise used, Selbstbehalt cap, own share above the bill.
    """
    values = {
        "bill": _decimal(bill, "Rechnungsbetrag"),
        "deductible": _decimal(deductible, "Franchise"),
        "deductible_used": _decimal(deductible_used, "Bereits angerechnete Franchise"),
        "copay_used": _decimal(copay_used, "Bereits bezahlter Selbstbehalt"),
        "own_share": _decimal(own_share, "Eigener Anteil"),
    }
    for amount in values.values():
        if amount is not None and amount < 0:
            return Impossible("negative_amount", amount, is_child=is_child)
    franchise = values["deductible"]
    if franchise is not None and franchise not in (DEDUCTIBLES_CHILD if is_child else DEDUCTIBLES_ADULT):
        return Impossible("invalid_franchise", franchise, is_child=is_child)
    used = values["deductible_used"]
    if used is not None and franchise is not None and used > franchise:
        return Impossible("deductible_over_franchise", used, franchise, is_child)
    cap = COPAY_CAP_CHILD if is_child else COPAY_CAP_ADULT
    if values["copay_used"] is not None and values["copay_used"] > cap:
        return Impossible("copay_over_cap", values["copay_used"], cap, is_child)
    share, bill_ = values["own_share"], values["bill"]
    if share is not None and bill_ is not None and share > bill_:
        return Impossible("share_over_bill", share, bill_, is_child)
    return None


def _money(value: Decimal | float | int | str, name: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except Exception as error:  # noqa: BLE001 - any parse error is a bad input
        raise ValueError(f"{name} ist kein Betrag: {value!r}") from error
    if not amount.is_finite():
        raise ValueError(f"{name} ist kein Betrag: {value!r}")
    if amount < 0:
        raise ValueError(f"{name} darf nicht negativ sein: {value}")
    return amount


def _chf(amount: Decimal) -> str:
    """CHF 1'200.00 style, as on CSS bills."""
    return f"CHF {amount.quantize(CENT, ROUND_HALF_UP):,.2f}".replace(",", "'")


def _message(found: Impossible) -> str:
    """German error text for logs and the tool result (the caller sees the template instead)."""
    if found.kind == "negative_amount":
        return f"Ein Betrag darf nicht negativ sein: {found.value}"
    if found.kind == "invalid_franchise":
        allowed = DEDUCTIBLES_CHILD if found.is_child else DEDUCTIBLES_ADULT
        who = "Kinder" if found.is_child else "Erwachsene"
        options = ", ".join(str(int(v)) for v in sorted(allowed))
        return f"Franchise {found.value} ist für {who} nicht möglich (erlaubt: {options})"
    if found.kind == "deductible_over_franchise":
        return "Die bereits angerechnete Franchise ist höher als die Franchise"
    if found.kind == "copay_over_cap":
        return f"Der bereits bezahlte Selbstbehalt ist höher als das Maximum von {_chf(found.limit)}"
    return "Der eigene Anteil ist höher als die Rechnung"


def calculate(
    bill: Decimal | float | int | str,
    deductible: Decimal | float | int | str,
    deductible_used: Decimal | float | int | str = 0,
    copay_used: Decimal | float | int | str = 0,
    is_child: bool = False,
    hospital_days: int | None = None,
    hospital_exempt: str | None = None,
) -> CostSplit:
    """Split one bill into deductible, co-payment and the insurer's share.

    `hospital_days`: chargeable days of a hospital stay on this bill (the exit day does not count,
    KVV Art. 104 para. 1bis); adds CHF 15 per day to what the insured person pays, unless
    `is_child` or `hospital_exempt` ("ausbildung", "mutterschaft") says none is due.

    Raises ValueError for inputs the law does not allow; the bot turns that into a
    clarifying question instead of guessing.
    """
    if found := impossible_input(bill=bill, deductible=deductible, deductible_used=deductible_used,
                                 copay_used=copay_used, is_child=is_child):
        raise ImpossibleInput(_message(found), found)
    bill_ = _money(bill, "Rechnungsbetrag")
    deductible_ = _money(deductible, "Franchise")
    deductible_used_ = _money(deductible_used, "Bereits angerechnete Franchise")
    copay_used_ = _money(copay_used, "Bereits bezahlter Selbstbehalt")
    cap = COPAY_CAP_CHILD if is_child else COPAY_CAP_ADULT

    if hospital_exempt is not None and hospital_exempt not in HOSPITAL_EXEMPT:
        raise ValueError(f"Unbekannte Ausnahme vom Spitalbeitrag: {hospital_exempt!r}")
    days: int | None = None
    if hospital_days is not None:
        if isinstance(hospital_days, bool) or Decimal(str(hospital_days)) != int(Decimal(str(hospital_days))):
            raise ValueError(f"Spitaltage müssen eine ganze Zahl sein: {hospital_days!r}")
        days = int(Decimal(str(hospital_days)))
        if not 0 <= days <= MAX_HOSPITAL_DAYS:
            raise ValueError(f"Spitaltage müssen zwischen 0 und {MAX_HOSPITAL_DAYS} liegen: {hospital_days}")

    open_deductible = deductible_ - deductible_used_
    deductible_part = min(bill_, open_deductible)
    rest = bill_ - deductible_part
    open_cap = cap - copay_used_
    copay_raw = (rest * COPAY_RATE).quantize(CENT, ROUND_HALF_UP)
    copay_part = min(copay_raw, open_cap)

    exempt = hospital = None
    if days is not None:
        exempt = "kind" if is_child else hospital_exempt
        # Never more than what is left of the bill, so the insurer's share stays >= 0.
        hospital = Decimal(0) if exempt else min(days * HOSPITAL_DAY_FEE, bill_ - deductible_part - copay_part)

    insured_pays = (deductible_part + copay_part + (hospital or 0)).quantize(CENT, ROUND_HALF_UP)
    insurer_pays = (bill_ - insured_pays).quantize(CENT, ROUND_HALF_UP)

    steps = [f"Rechnung {_chf(bill_)}"]
    if deductible_used_ > 0:
        steps.append(
            f"Franchise {_chf(deductible_)}, davon dieses Jahr schon {_chf(deductible_used_)} angerechnet: "
            f"noch offen {_chf(open_deductible)}"
        )
    steps.append(f"./. Franchise {_chf(deductible_part)} = Restbetrag {_chf(rest)}")
    if rest > 0:
        if copay_part < copay_raw:
            steps.append(
                f"davon 10 % Selbstbehalt wären {_chf(copay_raw)}, aber das Jahresmaximum von {_chf(cap)} "
                f"begrenzt ihn auf {_chf(copay_part)}"
            )
        else:
            steps.append(f"davon 10 % Selbstbehalt = {_chf(copay_part)}")
    else:
        steps.append("Die Rechnung liegt ganz in der Franchise, deshalb fällt noch kein Selbstbehalt an")
    if days is not None and exempt:
        steps.append(f"Spitalbeitrag: keiner, {_EXEMPT_STEP[exempt]}")
    elif days is not None:
        steps.append(
            f"Spitalbeitrag {days} {'Tag' if days == 1 else 'Tage'} × {_chf(HOSPITAL_DAY_FEE)} = {_chf(hospital)} "
            "(der Austrittstag zählt nicht; er zählt nicht zur Franchise oder zum Selbstbehalt und hat keine Obergrenze)"
        )
    hospital_text = f" + Spitalbeitrag {_chf(hospital)}" if hospital else ""
    steps.append(
        f"Sie bezahlen {_chf(insured_pays)} (Franchise {_chf(deductible_part)} + Selbstbehalt "
        f"{_chf(copay_part)}{hospital_text}), die Versicherung bezahlt {_chf(insurer_pays)}"
    )
    steps.append(
        f"Danach offen in diesem Kalenderjahr: Franchise {_chf(open_deductible - deductible_part)}, "
        f"Selbstbehalt bis zum Maximum {_chf(open_cap - copay_part)}"
    )

    return CostSplit(
        bill=bill_.quantize(CENT, ROUND_HALF_UP),
        deductible_part=deductible_part.quantize(CENT, ROUND_HALF_UP),
        copay_part=copay_part.quantize(CENT, ROUND_HALF_UP),
        insured_pays=insured_pays,
        insurer_pays=insurer_pays,
        deductible_remaining=(open_deductible - deductible_part).quantize(CENT, ROUND_HALF_UP),
        copay_cap_remaining=(open_cap - copay_part).quantize(CENT, ROUND_HALF_UP),
        steps=steps,
        hospital_days=days,
        hospital_contribution=None if hospital is None else hospital.quantize(CENT, ROUND_HALF_UP),
        hospital_exempt=exempt,
    )


@dataclass(frozen=True)
class YearStatus:
    """Where the insured person stands in one calendar year (CSS-87 year bar), without the premium.

    The annual maximum is Franchise + Selbstbehalt cap (KVG Art. 64, KVV Art. 103). The hospital
    contribution and the extra Selbstbehalt on some medicines are not part of it.
    """

    deductible: Decimal
    copay_cap: Decimal
    annual_max: Decimal  # deductible + copay_cap
    deductible_used: Decimal | None  # None: the caller did not say what they paid
    copay_used: Decimal | None
    paid: Decimal | None  # deductible_used + copay_used
    remaining: Decimal | None  # annual_max - paid: the most that can still come this year


def year_status(
    deductible: Decimal | float | int | str,
    paid: Decimal | float | int | str | None = None,
    is_child: bool = False,
) -> YearStatus:
    """The year bar for a Franchise and what was paid this year (`paid`, None = not said).

    Paid amounts count to the Franchise first, then to the Selbstbehalt (as the context bar, CSS-71).
    Raises ValueError for a Franchise that does not exist or more paid than the annual maximum.
    """
    deductible_ = _money(deductible, "Franchise")
    if deductible_ not in (DEDUCTIBLES_CHILD if is_child else DEDUCTIBLES_ADULT):
        raise ValueError(f"Franchise {deductible_} ist für {'Kinder' if is_child else 'Erwachsene'} nicht möglich")
    cap = COPAY_CAP_CHILD if is_child else COPAY_CAP_ADULT
    annual_max = deductible_ + cap
    if paid is None:
        return YearStatus(deductible_, cap, annual_max, None, None, None, None)
    paid_ = _money(paid, "Bereits bezahlt")
    if paid_ > annual_max:
        raise ValueError(f"Bereits bezahlt {paid_} ist mehr als das Jahresmaximum {annual_max}")
    used = min(paid_, deductible_)
    return YearStatus(deductible_, cap, annual_max, used, paid_ - used, paid_, annual_max - paid_)


def reconcile_statement(
    *, bill: Decimal, deductible: Decimal, deductible_part: Decimal, copay_part: Decimal,
    insured_pays: Decimal, insurer_pays: Decimal, annual_deductible_after: Decimal,
    annual_copay_after: Decimal,
) -> tuple[CostSplit, Decimal, Decimal]:
    """Check a statement against the calculator and recover the balances before this bill.

    A statement's annual balances are *after* the bill, while calculate() needs the
    balances *before* it. All subtraction and comparison of amounts stays here.
    """
    prior_deductible = _money(annual_deductible_after, "Jahresfranchise") - _money(
        deductible_part, "Franchiseanteil dieser Rechnung"
    )
    prior_copay = _money(annual_copay_after, "Jahresselbstbehalt") - _money(
        copay_part, "Selbstbehalt dieser Rechnung"
    )
    if prior_deductible < 0 or prior_copay < 0:
        raise ValueError("Die Jahreswerte passen nicht zu dieser Abrechnung")
    result = calculate(bill, deductible, prior_deductible, prior_copay)
    expected = (deductible_part, copay_part, insured_pays, insurer_pays)
    actual = (result.deductible_part, result.copay_part, result.insured_pays, result.insurer_pays)
    if actual != expected:
        raise ValueError("Die Beträge der Abrechnung passen nicht zur einfachen Kostenbeteiligung")
    return result, prior_deductible, prior_copay


# Function definition for Apertus tool calling (OpenAI-compatible "tools" format).
CALCULATOR_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "calculate_cost_sharing",
        "description": (
            "Splits one medical bill of Swiss basic health insurance into what the insured person pays "
            "(deductible and 10 % co-payment, capped per year) and what the insurer pays. "
            "Call it only when the bill amount and the deductible are known; otherwise ask for them. "
            "For a hospital stay pass the chargeable days (without the exit day). "
            "Not for medicines with 40 % co-payment or insurer-specific models."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "bill": {"type": "number", "minimum": 0, "description": "Bill amount in CHF"},
                "deductible": {
                    "type": "number",
                    "enum": [0, 100, 200, 300, 400, 500, 600, 1000, 1500, 2000, 2500],
                    "description": "Chosen annual deductible (Franchise) in CHF",
                },
                "deductible_used": {
                    "type": "number",
                    "minimum": 0,
                    "default": 0,
                    "description": "Deductible already used this calendar year in CHF (0 if none)",
                },
                "copay_used": {
                    "type": "number",
                    "minimum": 0,
                    "default": 0,
                    "description": "Co-payment (Selbstbehalt) already paid this calendar year in CHF",
                },
                "is_child": {
                    "type": "boolean",
                    "default": False,
                    "description": "True for children and youth up to 18",
                },
                "hospital_days": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Chargeable days of a hospital stay on this bill, without the exit day",
                },
                "hospital_exempt": {
                    "type": "string",
                    "enum": list(HOSPITAL_EXEMPT),
                    "description": "Why no hospital contribution is due: young adult in education, maternity",
                },
            },
            "required": ["bill", "deductible"],
        },
    },
}


def run_tool(arguments: dict) -> dict:
    """Execute a tool call from Apertus; errors come back as text for a clarifying question."""
    try:
        return calculate(**arguments).as_dict()
    except ImpossibleInput as error:
        return {"error": str(error), "impossible": error.impossible.as_dict()}
    except (TypeError, ValueError) as error:
        return {"error": str(error)}
