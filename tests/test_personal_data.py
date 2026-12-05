import pytest

from src.stt.personal_data import detect_personal_data


@pytest.mark.parametrize(
    "text",
    [
        # Real model output from CSS-9 file 10
        "Ich habe die Rechnung auch vor mir und könnte Ihnen meine Versichertennummer und die Angaben darauf auch vorlesen.",
        "Meine AHV-Nummer ist 756.1234.5678.97",
        "die Nummer ist 756 1234 5678 97",
        "Policennummer 12 345 678",
        "ich bin am 12.03.1998 geboren",
        "mon numéro d'assuré est",
        "date de naissance",
    ],
)
def test_flags_personal_data(text):
    assert detect_personal_data(text)


@pytest.mark.parametrize(
    "text",
    [
        "Meine Franchise ist dreihundert Franken und die Rechnung 1'000 Franken.",
        "Ich war im Dezember beim Arzt und die Rechnung habe ich im Januar bekommen.",
        "J'ai reçu une facture de médecin de 200 francs.",
        "My deductible is 300 francs and the bill is 1,000 francs. How much do I pay?",
    ],
)
def test_ignores_normal_questions(text):
    assert not detect_personal_data(text)


@pytest.mark.parametrize(
    "text",
    [
        # CSS-77: Whisper writes a spoken English number as words, so the keyword must catch it
        "My insurance number is seven hundred fifty-six one thousand two hundred thirty-four. Can you check my bill?",
        "My date of birth is the third of May.",
        "Here is my policy number.",
    ],
)
def test_flags_english_identifiers(text):
    assert detect_personal_data(text)
