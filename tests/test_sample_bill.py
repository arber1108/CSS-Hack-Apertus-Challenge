"""CSS-57: both challenge PDFs must reconcile, and unsupported documents stay out."""

from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter

from src import sample_bill

DATA = Path(__file__).parents[1] / "data"


@pytest.mark.parametrize(
    ("filename", "deductible", "insured", "insurer", "remaining"),
    [
        ("synthetic_leistungsabrechnung.pdf", "500.00", "570.00", "630.00", "0.00"),
        ("synthetic_leistungsabrechnung_v2.pdf", "2500.00", "1200.00", "0.00", "1300.00"),
    ],
)
def test_samples_reconcile(filename, deductible, insured, insurer, remaining):
    bill = sample_bill.read_sample_bill((DATA / filename).read_bytes())
    assert bill.calculator_args() == {
        "bill": "1200.00", "deductible": deductible, "deductible_used": "0.00", "copay_used": "0.00",
    }
    assert (str(bill.split.insured_pays), str(bill.split.insurer_pays),
            str(bill.split.deductible_remaining)) == (insured, insurer, remaining)
    prompt = bill.safe_context()
    assert all(word not in prompt for word in ("Anna", "Lea", "Musterweg", "Versicherten-Nr.",
                                               "Konsultation", "Laboruntersuchung", "Röntgenaufnahme"))


def test_sample_copy_does_not_need_an_exact_hash():
    data = (DATA / "synthetic_leistungsabrechnung.pdf").read_bytes() + b"\n% demo copy\n"
    assert sample_bill.read_sample_bill(data).split.insured_pays == 570


def test_non_pdf_is_rejected():
    with pytest.raises(sample_bill.SampleBillError) as caught:
        sample_bill.read_sample_bill(b"not a PDF")
    assert caught.value.code == "invalid_pdf"


def test_pdf_without_text_is_reported():
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buffer = BytesIO()
    writer.write(buffer)
    data = buffer.getvalue()
    with pytest.raises(sample_bill.SampleBillError) as caught:
        sample_bill.read_sample_bill(data)
    assert caught.value.code == "unreadable_pdf"
