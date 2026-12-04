"""Manual test page for the cost-sharing calculator (src/calculator.py).

Run: uv run python -m manual_tests.calculator
Calls `run_tool`, the same entry point Apertus uses for the tool call.
"""

from manual_tests._serve import Field, serve
from src.calculator import run_tool

FIELDS = [
    Field("bill", "Rechnungsbetrag (bill)", "number", 1000, "CHF"),
    Field(
        "deductible",
        "Franchise (deductible)",
        "number",
        300,
        "adults: 300, 500, 1000, 1500, 2000, 2500 · children: 0–600 · try others to see the error",
    ),
    Field("deductible_used", "Franchise schon angerechnet (deductible_used)", "number", "", "CHF this year, empty = 0"),
    Field("copay_used", "Selbstbehalt schon bezahlt (copay_used)", "number", "", "CHF this year, empty = 0"),
    Field("is_child", "Kind (is_child)", "checkbox", False, "up to 18: no ordinary deductible, cap CHF 350"),
]

# Same cases as tests/test_calculator.py, so the expected result is known.
PRESETS = {
    "1000 / 300 → pays 370": {"bill": 1000, "deductible": 300},
    "Anna 1200 / 500 → 570": {"bill": 1200, "deductible": 500},
    "Lea 1200 / 2500 → 1200": {"bill": 1200, "deductible": 2500},
    "Cap reached 20000 / 300 → 1000": {"bill": 20000, "deductible": 300},
    "Franchise used up → 20": {"bill": 200, "deductible": 300, "deductible_used": 300},
    "Child 1000 / 0": {"bill": 1000, "deductible": 0, "is_child": True},
    "Invalid: Franchise 400": {"bill": 1000, "deductible": 400},
}

if __name__ == "__main__":
    serve(
        "Manual test: Franchise / Selbstbehalt calculator",
        FIELDS,
        run_tool,
        PRESETS,
        intro="Splits one bill into deductible, 10 % co-payment and the insurer's share. "
        "Click a preset or fill in the fields and press Run.",
    )
