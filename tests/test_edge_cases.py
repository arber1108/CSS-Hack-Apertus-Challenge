"""The synthetic edge cases (data/edge_cases.json) stay valid: schema, regexes and calculator amounts."""

import json
import re
from pathlib import Path

from src.calculator import calculate
from src.testset import BEHAVIOURS

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "data" / "edge_cases.json").read_text(encoding="utf-8"))["cases"]


def test_ids_unique_and_fields_valid():
    assert len({c["id"] for c in CASES}) == len(CASES)
    for case in CASES:
        assert case["category"] and case["input"].strip()
        assert case["expected_behaviour"] in BEHAVIOURS
        assert set(case.get("also_accepted", [])) <= set(BEHAVIOURS)
        for pattern in case["must_include"] + case["must_not_include"]:
            re.compile(pattern)


def test_expected_amounts_match_the_calculator():
    for case in CASES:
        for expected in case.get("expected_amounts", []):
            split = calculate(**expected["input"])
            assert float(split.insured_pays) == expected["insured_pays"], case["id"]
            assert float(split.insurer_pays) == expected["insurer_pays"], case["id"]
