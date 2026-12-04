"""The caller's own cost-sharing settings, picked in the widget's context bar (CSS-71).

The caller picks adult or child, their Franchise (fixed steps, KVV Art. 93) and how much they
already paid this calendar year. The Selbstbehalt is not selectable: it is fixed by law (10 %,
40 % for some medicines, cap 700 adults / 350 children, KVG Art. 64, KVV Art. 103).

The browser sends the settings with each turn and keeps them in memory only; the server neither
stores nor logs them (CSS-30). What the caller says in the current turn wins over the bar.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from src.calculator import COPAY_CAP_ADULT, COPAY_CAP_CHILD, DEDUCTIBLES_ADULT, DEDUCTIBLES_CHILD


@dataclass(frozen=True)
class Profile:
    """Settings from the context bar. `paid` is everything paid this year (Franchise first, then Selbstbehalt)."""

    deductible: int | None = None
    paid: Decimal = Decimal(0)
    is_child: bool = False

    def __post_init__(self) -> None:
        allowed = DEDUCTIBLES_CHILD if self.is_child else DEDUCTIBLES_ADULT
        if self.deductible is not None and Decimal(self.deductible) not in allowed:
            raise ValueError(f"Franchise {self.deductible} does not exist for {'children' if self.is_child else 'adults'}")
        if self.paid < 0:
            raise ValueError("paid must not be negative")
        if self.paid and self.deductible is None:
            raise ValueError("paid needs a Franchise")
        if self.deductible is not None and self.paid > self.deductible + self.cap:
            raise ValueError("paid is more than Franchise plus Selbstbehalt cap")

    @property
    def cap(self) -> Decimal:
        return COPAY_CAP_CHILD if self.is_child else COPAY_CAP_ADULT

    @property
    def deductible_used(self) -> Decimal:
        """Paid amounts count to the Franchise first; only above it the 10 % Selbstbehalt starts."""
        return min(self.paid, Decimal(self.deductible or 0))

    @property
    def copay_used(self) -> Decimal:
        return self.paid - self.deductible_used

    @property
    def empty(self) -> bool:
        return self.deductible is None and not self.is_child

    def sentence(self) -> str:
        """The settings in the caller's words (German), for the router, the calculator and Apertus.

        Phrased so the router's input rules (src/router/inputs.py) read it like a caller would say it.
        """
        parts = []
        if self.is_child:
            parts.append("Es geht um mein Kind.")
        if self.deductible is not None:
            text = f"Meine Franchise ist {self.deductible} Franken"
            if self.deductible_used:
                text += f", davon schon {_chf(self.deductible_used)} Franken bezahlt"
            if self.copay_used:
                text += f" und schon {_chf(self.copay_used)} Franken Selbstbehalt bezahlt"
            parts.append(text + ".")
        return " ".join(parts)


def _chf(value: Decimal) -> str:
    return f"{value.normalize():f}"


def from_request(data: dict | None) -> Profile | None:
    """Profile from the request body `profile`, or None when nothing was picked. Raises ValueError."""
    if not data:
        return None
    deductible = data.get("deductible")
    profile = Profile(
        deductible=int(deductible) if deductible is not None else None,
        paid=Decimal(str(data.get("paid") or 0)),
        is_child=bool(data.get("is_child")),
    )
    return None if profile.empty else profile
