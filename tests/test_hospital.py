"""Hospital stay in the caller's words (CSS-87, src/hospital.py): days by rule, never by the model."""

import pytest

from src.hospital import hospital_days, hospital_exempt


@pytest.mark.parametrize(("text", "days"), [
    ("Ich war 5 Tage im Spital", 4),  # the exit day is free
    ("3 Nächte im Spital", 3),
    ("i bi drü täg im spital gsi", 2),
    ("J'ai été hospitalisé 4 jours", 3),
    ("Sono stato in ospedale cinque giorni", 4),
    ("I spent two nights in hospital", 2),
    ("one day in hospital", 0),
])
def test_hospital_days(text, days):
    assert hospital_days(text) == days


@pytest.mark.parametrize("text", ["3 Tage krank, Rechnung 800", "Spitalrechnung 8000, Franchise 300", "Hallo"])
def test_no_hospital_stay(text):
    assert hospital_days(text) is None


@pytest.mark.parametrize(("turns", "reason"), [
    (["Ich bin 22 und studiere"], "ausbildung"),
    (["Ich mache eine Lehre", "war 3 Tage im Spital"], "ausbildung"),
    (["Je suis étudiant"], "ausbildung"),
    (["Ich bin 30 und studiere"], None),
    (["Spital nach der Geburt"], "mutterschaft"),
    (["Rechnung 800, Franchise 300"], None),
])
def test_hospital_exempt(turns, reason):
    assert hospital_exempt(turns) == reason
