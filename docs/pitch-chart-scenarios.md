# Pitch: demo scenarios that always show a chart

Questions to type or say in the live demo so the answer comes with a chart (CSS-82..87). Each one is
checked in `tests/test_pitch_scenarios.py`: the rules before the model let it through, the calculator
and `src/chart.py` give the chart below. The route still comes from the 8B router and the text from the
70B, so do one dry run on the demo machine before the pitch.

When a chart appears (`src/chart.py`, `docs/stage-2-answer-and-speech.md` §6.1):

- **Bar (`split`)**: the turn was calculated, so the question names a **bill amount and a Franchise**.
- **Curve (`curve`)**: an explain answer to a question about **how Franchise / Selbstbehalt work**.
- **No chart**: clarify (an amount is missing), decline ("which Franchise should I take?"), medical,
  handover, out of scope.

## The scenarios

Say them as written. Amounts with a word ("Franken") and a valid Franchise (300, 500, 1000, 1500,
2000, 2500 for adults).

| # | Chart | Say / type | What the jury sees |
|---|---|---|---|
| 1 | Curve, example | «Was ist der Unterschied zwischen Franchise und Selbstbehalt?» | Curve with the ordinary Franchise 300, marked as an example: phase 1 Franchise, phase 2 10 % Selbstbehalt, phase 3 cap at CHF 1'000 from CHF 7'300 costs. Move the slider. |
| 2 | Curve, Swiss German | «Chönd Sie mir erkläre, wie das mit de Franchise und em Selbstbehalt funktioniert?» | Same curve, answer text in dialect. |
| 3 | Curve, own Franchise | Pick **Franchise 2'500** in the context bar, then: «Wie funktioniert der Selbstbehalt?» | Curve for 2'500 (no "example" label): cap reached at CHF 9'500 costs, at most CHF 3'200 a year. |
| 4 | Bar, the CSS case | «Meine Franchise ist 300 Franken und ich habe eine Arztrechnung über 1'000 Franken bekommen. Wie viel zahle ich selbst und wie viel übernimmt die Versicherung?» | CHF 300 Franchise + CHF 70 Selbstbehalt = CHF 370 yourself, insurer CHF 630 (T2). Move the bill slider. |
| 5 | Bar, Swiss German | «I ha e Rächnig vo 1'000 Franke übercho und mini Franchise isch 300 Franke. Wie viel muess i sälber zahle?» | Same bar as 4, answer in dialect. |
| 6 | Bar, Franchise not reached | «Ich habe eine Arztrechnung über 200 Franken. Meine Franchise ist 300 Franken und ich habe dieses Jahr noch nichts bezahlt. Wie viel zahle ich?» | All CHF 200 from the Franchise, insurer CHF 0, CHF 100 Franchise still open. |
| 7 | Bar, cap reached | «Ich habe eine Rechnung über 12'000 Franken und meine Franchise ist 300 Franken. Wie viel muss ich selbst bezahlen?» | CHF 300 + CHF 700 (annual cap) = CHF 1'000 yourself, insurer CHF 11'000. |
| 8 | Bar, hospital | «Ich war 5 Tage im Spital. Die Rechnung ist 8'000 Franken, meine Franchise 300. Wie viel zahle ich selbst?» | CHF 300 + CHF 700 + CHF 60 Spitalbeitrag (4 days, exit day free) = CHF 1'060, insurer CHF 6'940. Move the days slider. |

Suggested order for a short pitch: 1 (concept), 4 (the CSS example with numbers), 8 (hospital, the
interactive bar), then 3 if there is time (personal curve via the context bar).

## What breaks the chart

- **No bill or no Franchise** in a cost question («Ich habe eine Rechnung, was muss ich zahlen?»): the bot
  asks back (T8, correct behaviour), no chart.
- **"Not sure how much is already paid"** («ich weiss nicht, wie viel Franchise noch offen ist», T4):
  the bot asks back. Say «noch nichts bezahlt» or name the amount.
- **Amounts in a curve question** («Ich habe 2'500 Franchise, wie funktioniert das?»): the extractor may
  treat it as a calculation without a bill and ask back. Use the context bar for the own Franchise (3).
- **Cost words in a curve question** («… in welcher Reihenfolge ich zahlen muss»): same risk. Keep curve
  questions to "how does it work / what is the difference".
- **A recommendation** («Welche Franchise lohnt sich für mich?»): decline by rule, no chart (G1).
- **A Franchise that does not exist** (e.g. 400): the bot says so (CSS-108), no chart.
- **Your own bill or insurance number**: decline (T10), no chart.

## Check

`uv run pytest tests/test_pitch_scenarios.py` runs all eight through the real pipeline with the rules
before the model and a fake Apertus (fixed answers); it fails when a code change would drop one of these
charts. Charts by hand without the backend: `uv run python -m manual_tests.chart_split` and
`uv run python -m manual_tests.explainer_curve`.
