import pytest

from src.stt.amounts import extract_amounts


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Real model output from CSS-9 (files 02, 04, 09)
        ("Nehmen wir mal an, mein Franchise ist dreihundert Franken und ich bekomme eine anerkannte "
         "Doktorrechnung von eintausend Franken.", [300, 1000]),
        ("J'ai reçu une facture de médecin de 200 francs. Dois-je payer ces 200 francs entièrement",
         [200, 200]),
        ("Wenn ich eine Rechnung über 1'000 Franken habe und meine Franchise dreihundert Franken ist",
         [1000, 300]),
        # Formats
        ("CHF 1’000 und Fr. 2500.50", [1000, 2500.5]),
        ("zwischen 300 und 2’500 Franken", [2500]),  # two numbers, never summed to 2800
        ("Franchise zwischen CHF 300 und CHF 2'500", [300, 2500]),
        ("eine Rechnung von 1.000 Franken", [1000]),
        ("zweihundertfünfundzwanzig Franken", [225]),
        ("tausendfünfhundert Franken", [1500]),
        ("füfhundert Franke und zwöi tuusig Franke", [500, 2000]),
        ("deux cents francs et mille deux cents francs", [200, 1200]),
        ("quatre-vingts francs", [80]),
        ("duemila franchi", [2000]),
        ("meine Franchise ist 300", [300]),
        # Not amounts
        ("10 % Selbstbehalt", []),
        ("zehn Prozent quote-part", []),
        ("dix pour cent de quote-part", []),
        ("Die Rechnung von 2024", []),
        ("Ich habe eine Rechnung bekommen.", []),
        ("Ich war im Dezember beim Arzt", []),
    ],
)
def test_extract_amounts(text, expected):
    assert extract_amounts(text) == expected


def test_spoken_amounts_after_a_money_noun_without_currency():
    # Live test 4 Dec: "Franchise ist dreihundert, Rechnung ist eintausend" made the bot ask back.
    text = "Hallo, Franchise ist dreihundert, Rechnung ist eintausend, wie viel muss ich noch bezahlen?"
    assert extract_amounts(text) == [300, 1000]
    assert extract_amounts("Mini Franchise isch drüühundert und d Rächnig tuusig") == [300, 1000]


def test_small_or_year_words_after_a_money_noun_are_not_amounts():
    assert extract_amounts("eine Rechnung von zwei Seiten") == []
    assert extract_amounts("Die Franchise ist zweitausendzwanzig gestiegen") == []
