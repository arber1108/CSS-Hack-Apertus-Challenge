"""Read the CSS challenge's synthetic statement layout without retaining PDF text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO

from pypdf import PdfReader

from src.calculator import CostSplit, reconcile_statement

MAX_PDF_BYTES = 100_000
_AMOUNT = r"([\d'’]+\.\d{2})"


class SampleBillError(ValueError):
    """An upload is not one of the supported, readable sample statements."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class SampleBill:
    split: CostSplit
    deductible: Decimal
    deductible_used_before: Decimal
    copay_used_before: Decimal

    def calculator_args(self) -> dict:
        return {
            "bill": str(self.split.bill),
            "deductible": str(self.deductible),
            "deductible_used": str(self.deductible_used_before),
            "copay_used": str(self.copay_used_before),
        }

    def safe_context(self, lang: str = "de") -> str:
        """Only labelled numbers from a verified synthetic example go to Apertus."""
        amounts = (self.split.bill, self.deductible, self.deductible_used_before, self.copay_used_before)
        templates = {
            "de": ("Synthetische ambulante Grundversicherungs-Abrechnung: Rechnungsbetrag CHF {}, "
                   "Jahresfranchise CHF {}, vor dieser Rechnung angerechnete Franchise CHF {} "
                   "und Selbstbehalt CHF {}. Erkläre die Aufteilung und prüfe sie mit dem Python-Rechner."),
            "fr": ("Décompte synthétique ambulatoire de l'assurance de base : montant CHF {}, "
                   "franchise annuelle CHF {}, franchise déjà utilisée avant ce décompte CHF {} "
                   "et quote-part déjà payée CHF {}. Explique la répartition et vérifie-la avec le calculateur Python."),
            "it": ("Conteggio sintetico ambulatoriale dell'assicurazione di base: importo CHF {}, "
                   "franchigia annua CHF {}, franchigia già utilizzata prima di questo conteggio CHF {} "
                   "e aliquota già pagata CHF {}. Spiega la ripartizione e verificala con il calcolatore Python."),
        }
        return templates.get(lang, templates["de"]).format(*amounts)


def _field(text: str, pattern: str) -> tuple[Decimal, ...]:
    matches = re.findall(pattern, text, re.M)
    if len(matches) != 1:
        raise SampleBillError("unreadable_pdf")
    values = matches[0] if isinstance(matches[0], tuple) else (matches[0],)
    return tuple(Decimal(v.replace("'", "").replace("’", "")) for v in values)


def read_sample_bill(data: bytes) -> SampleBill:
    if len(data) > MAX_PDF_BYTES:
        raise SampleBillError("too_large")
    if not data.startswith(b"%PDF-"):
        raise SampleBillError("invalid_pdf")
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        if len(reader.pages) != 1:
            raise SampleBillError("invalid_pdf")
        text = reader.pages[0].extract_text()
    except SampleBillError:
        raise
    except Exception as error:
        raise SampleBillError("invalid_pdf") from error
    if not text.strip():
        raise SampleBillError("unreadable_pdf")
    if ("SYNTHETISCHES BEISPIEL" not in text or "KEIN ECHTES DOKUMENT" not in text
            or "Leistungsabrechnung Grundversicherung (ambulant)" not in text):
        raise SampleBillError("invalid_pdf")
    try:
        bill, deductible_part, copay_part, insurer_pays = _field(
            text, rf"^Total\s+{_AMOUNT}\s+{_AMOUNT}\s+{_AMOUNT}\s+{_AMOUNT}\s*$"
        )
        (insured_pays,) = _field(text, rf"^Ihr Anteil in dieser Abrechnung: CHF\s+{_AMOUNT}")
        annual_deductible_after, deductible = _field(
            text, rf"^Franchise im Kalenderjahr \d{{4}}: CHF\s+{_AMOUNT}\s+von CHF\s+{_AMOUNT}"
        )
        (annual_copay_after,) = _field(text, rf"^Selbstbehalt im Kalenderjahr \d{{4}}: CHF\s+{_AMOUNT}")
        split, deductible_used_before, copay_used_before = reconcile_statement(
            bill=bill, deductible=deductible, deductible_part=deductible_part, copay_part=copay_part,
            insured_pays=insured_pays, insurer_pays=insurer_pays,
            annual_deductible_after=annual_deductible_after, annual_copay_after=annual_copay_after,
        )
    # ArithmeticError: an amount too large for the calculator's rounding (decimal.InvalidOperation) gave a
    # 500 before CSS-120; it is an unreadable statement like any other that does not reconcile.
    except (ValueError, ArithmeticError) as error:
        raise SampleBillError("unreadable_pdf") from error
    return SampleBill(split, deductible, deductible_used_before, copay_used_before)
