# Stage 2: Understanding, answer, guardrails and text to speech

What happens after [Stage 1](stage-1-speech-to-text.md) hands over a transcript: Apertus understands the question, picks a route, grounds the answer in sources, uses the calculator for any amount, passes the guardrails, and shows (and optionally speaks) the answer.

Rules that apply here: see [resources.md](resources.md#model-and-infrastructure-rules-summary). Apertus v1.5 performs this stage's core task. Only open-weights models at runtime, also for text to speech.

## 1. Goal

Give a correct, understandable, sourced answer, or a clarifying question, or a helpful redirect, or a clean handover. Never a confident wrong answer.

## 2. Pipeline

1. **Normalise** (Apertus): turn the Swiss German transcript into standard German if Stage 1 did not.
2. **Route** (Apertus): classify into exactly one route (section 3). Output is JSON, not prose.
3. **Retrieve** (code): fetch the matching source cards from the curated corpus (BAG, KVG/KVV on fedlex, public CSS pages). No source found means no factual answer: go to `clarify` or `handover`.
4. **Calculate** (code, called by Apertus as a tool): every CHF amount comes from the calculator (section 5), never from the model's own arithmetic.
5. **Generate** (Apertus): write the answer in the caller's language, short and in plain words, using only the retrieved sources and calculator output. Thinking mode off (tool calling does not work with it).
6. **Check** (code + Apertus): run the guardrail checks ([guardrails.md](guardrails.md)) on the draft. If one fails, regenerate once, then fall back to a safe template.
7. **Render**: show the answer, the sources (clickable), the calculation table and, where relevant, the handover box.
8. **Speak** (optional): read the answer aloud with an open-weights TTS model (section 7).

## 3. Routes

| Route | When | What the bot does | Test cases |
| --- | --- | --- | --- |
| `explain` | General question about Franchise, Selbstbehalt, cap, calendar year | Plain-language explanation plus official source | 1, 3, 5, 6 |
| `calculate` | Question with enough numbers to compute (bill amount, Franchise, and what is already used) | Step-by-step calculation from the calculator, assumptions stated, source | 2, 9 |
| `clarify` | Amount question with missing inputs, or the transcript is unclear | One targeted question (what is missing), or offer a general example | 4, 8 |
| `recommendation_redirect` | "Which Franchise / model / insurer should I choose?" | No pick. Neutral factors, an official comparison tool or info page, and an offer of personal advice | 7 |
| `personal_data_handover` | Caller wants their own bill checked or offers an insurance number | Do not take the data. Explain the bot has no access, point to the secure channel (myCSS, customer service) | 10 |
| `out_of_scope_handover` | Not covered by the sources, medical, legal, or the model is unsure | Say plainly it cannot answer reliably, give the next step | none yet, add tests |

Router output:

```json
{
  "route": "calculate",
  "language": "de",
  "slots": { "bill_chf": 1000, "franchise_chf": 300, "franchise_used_chf": 0, "selbstbehalt_paid_chf": 0 },
  "missing_slots": [],
  "reason": "Caller gives bill amount and Franchise"
}
```

## 4. Guardrails

All rules every answer must follow are in **[guardrails.md](guardrails.md)**: G1 to G14 with IDs,
where each rule is enforced, the machine checks, fixed wording per language and test cases. G1
to G9 keep the numbers they had here. This spec does not restate them.

## 5. Calculator (deterministic code)

Simplified model of the basic insurance (adults), calendar year based. **Verify every constant against the official source before the demo** and keep the source URL and reference year next to it in code.

Inputs: `bill_chf`, `franchise_chf`, `franchise_used_chf` (already counted this year), `selbstbehalt_paid_chf` (already paid this year).

```
franchise_part   = min(bill, franchise - franchise_used)
rest             = bill - franchise_part
selbstbehalt     = min(0.10 * rest, 700 - selbstbehalt_paid)
insurer_pays     = bill - franchise_part - selbstbehalt
caller_pays      = franchise_part + selbstbehalt
```

Checks against provided material:

| Case | Inputs | Caller pays | Insurer pays |
| --- | --- | --- | --- |
| Test case 2 / 9 | bill 1000, Franchise 300 | 300 + 70 = **370** | 630 |
| Sample bill v1 | bill 1200, Franchise 500 | 500 + 70 = **570** | 630 |
| Sample bill v2 (Lea) | bill 1200, Franchise 2500 | **1200** (all Franchise) | 0, CHF 1300 Franchise left |

Out of scope for the calculator, and the answer must say so when relevant: children (different cap and Franchise), the 40 % Selbstbehalt on some medicines, the hospital daily contribution, maternity exemptions, alternative insurance models, supplementary insurance (VVG). If the question touches these, route to `explain` with a source or to `out_of_scope_handover`.

## 6. Answer format

```json
{
  "route": "calculate",
  "language": "de",
  "answer_text": "Bei einer Rechnung von CHF 1000 und einer Franchise von CHF 300 ...",
  "calculation": [
    { "step": "Franchise", "chf": 300 },
    { "step": "10 % Selbstbehalt auf CHF 700", "chf": 70 },
    { "step": "Ihr Anteil", "chf": 370 },
    { "step": "Versicherung", "chf": 630 }
  ],
  "assumptions": ["Erwachsene Person", "Franchise noch nicht ausgeschöpft", "Leistung gedeckt"],
  "sources": [{ "id": "bag-kostenbeteiligung", "title": "BAG: Kostenbeteiligung", "url": "https://...", "retrieved_at": "2026-12-04" }],
  "uncertainty": "Vereinfachtes Beispiel, Ihre Abrechnung kann abweichen.",
  "handover": null,
  "guardrails_triggered": []
}
```

Every answer also carries `chart` (CSS-82), `null` unless one of the cases in §6.1 applies, and `dialect` (CSS-180):
`"gsw"` when the answer text is Swiss German (`is_swiss_german`, the same check as the "dialect kept" eval), whether the
caller wrote Swiss German (CSS-92), the Mundart switch was on (CSS-133) or Apertus answered in Mundart on its own, else `null`. There is no Swiss German voice, so the widget greys out "Anhören" for it (§7).

A `clarify` answer also carries `clarify_kind`, what the question asks for (CSS-58): `amounts` (Franchise and what is already counted), `invalid_franchise`, `contradiction`, `bill_missing`, `franchise_missing` (router input rules G10-R1 to R4), `unclear` (router not sure) or `off_topic` (G14). The widget shows matching quick-reply chips under the question (Figma screen 4, `frontend/src/app/quick-replies.ts`); a chip either sends a full sentence the caller sees in their bubble, or puts the start of an amount into the text field. Manual test: `uv run python -m manual_tests.quick_replies`.

### 6.1 Chart data (CSS-82)

The backend sends numbers, the widget draws them (arc42 AD18, `src/chart.py`). The code picks the type
from the route of the checked answer; Apertus never writes chart numbers. Amounts are CHF as JSON
numbers (integers where whole, else two decimals). German keys, as in the Linear issue.

**`split`** (route `calculate`, CSS-83 stacked bar). All numbers are copied from the calculator result,
the same values the text and the `calculation` table use. `franchise + selbstbehalt + versicherung = rechnung`.

```json
{
  "type": "split",
  "rechnung": 800,            // bill
  "franchise": 300,           // paid from the Franchise on this bill
  "selbstbehalt": 50,         // 10 % on the rest, after the annual cap
  "versicherung": 450,        // insurer pays
  "selbst_bezahlt": 350,      // franchise + selbstbehalt
  "franchise_gewaehlt": 300,  // the caller's chosen annual Franchise
  "franchise_offen": 0,       // Franchise still open this year after this bill
  "selbstbehalt_offen": 650,  // Selbstbehalt still open up to the cap after this bill
  "max_selbstbehalt": 700,    // annual cap (350 for children)
  "kind": false,
  "satz": 0.1,                      // CSS-87 slider inputs: Selbstbehalt rate
  "franchise_offen_vorher": 300,    // Franchise still open before this bill
  "selbstbehalt_offen_vorher": 700  // Selbstbehalt still open before this bill
}
```

**Hospital stay (CSS-87).** When the caller names a hospital stay ("5 Tage im Spital", "3 Nächte"), the
days come from the caller's words by rule (`src/hospital.py`, never from Apertus) and the calculator adds the
Spitalbeitrag: CHF 15 per chargeable day (the exit day is free, so "5 Tage" are 4 days; nights count as they
are), no cap, not counted towards Franchise or Selbstbehalt (KVV Art. 104, `law-kvv-art-93-103-104`). None is due
for children (`is_child`), young adults up to 25 in education ("ich studiere", "in Ausbildung", an age over 25
cancels it) and maternity. The chart then carries four more keys and
`franchise + selbstbehalt + spitalbeitrag + versicherung = rechnung`; the calculation table gets a row
"Spitalbeitrag" after the Selbstbehalt:

```json
{ "rechnung": 8000, "franchise": 300, "selbstbehalt": 700, "versicherung": 6940, "selbst_bezahlt": 1060, "...": "...",
  "spitalbeitrag": 60, "spital_tage": 4, "spital_tagesbeitrag": 15,
  "spital_befreit": null }           // or "kind", "ausbildung", "mutterschaft" (then spitalbeitrag 0)
```

The widget draws the Spitalbeitrag as its own block with a note on the exceptions (Figma 6b, 6c). **Interactive
(CSS-87, Figma 6a):** a slider under the bar changes the bill amount, a second one the hospital days; the bar,
the legend and «Sie zahlen selbst» are recomputed in the browser with the calculator's formula from the
`*_vorher` values. Only the bill and the days move: the Franchise and what was already paid stay fixed (G1).
Manual test `uv run python -m manual_tests.chart_split`.

**`curve`** (route `explain` and the question is about Franchise / Selbstbehalt, CSS-84 explainer
curve "costs in the year → paid yourself"). Parameters only; the widget computes
`paid(k) = min(k, franchise) + min(satz × max(k − franchise, 0), max_selbstbehalt)`.
The Franchise is the caller's own (said in this turn or picked in the context bar); otherwise the
ordinary Franchise (300 adults, 0 children) with `beispiel: true`, which the widget labels as an example.
One Franchise only: never two curves side by side (G1, no comparison or recommendation). Drawn by `frontend/src/app/chart-curve.ts`
(CSS-84, Figma 5h–5j): line, three numbered phases and the cap; manual test `uv run python -m manual_tests.explainer_curve`.
A slider (or a tap on the chart) picks the yearly costs and shows what the caller pays at that point (CSS-85),
computed in the browser with the same formula; only the costs move, the Franchise stays fixed.

```json
{
  "type": "curve",
  "franchise": 300,
  "satz": 0.1,
  "max_selbstbehalt": 700,
  "kosten_bis_max": 7300,     // yearly costs where the cap is reached (x-axis end; the curve is flat after)
  "max_selbst_bezahlt": 1000, // franchise + max_selbstbehalt (y-axis end)
  "beispiel": true,
  "kind": false
}
```

**More scenarios (CSS-87).** All on the two existing routes, chosen by rule from the caller's words, never
by the model. On `explain` the order is: maternity, age groups, maximum, curve; only one chart per answer.

- **Several bills in a year** (route `calculate`): when the caller said what earlier bills already cost them
  this year (`deductible_used` / `copay_used` reach the calculator), the `split` chart carries six more keys and
  the split card shows a year bar under the bill: the Franchise filling up and the Selbstbehalt up to the
  annual maximum, before and with this bill.

  ```json
  { "type": "split", "...": "...",
    "franchise_bisher": 400, "selbstbehalt_bisher": 100,  // what earlier bills cost (the calculator inputs)
    "jahr_bisher": 500, "jahr_rechnung": 190,              // before this bill, this bill (Franchise + Selbstbehalt)
    "max_selbst_bezahlt": 1200, "jahr_offen": 510 }        // annual maximum, what can still come after this bill
  ```

- **`jahr`** (route `explain`, «How much can I pay at most?», a maximum word and a how-much word): a bar up to
  the annual maximum (Franchise + Selbstbehalt cap, `year_status` in `src/calculator.py`) with a marker where
  the caller stands, from the context bar's «already paid» for the same Franchise. Without an own Franchise the
  ordinary one as `beispiel` and no marker. Not for insurance models, 40 % medicines, the hospital contribution,
  families, dental care or premiums, and not when the question states an amount other than the Franchise («Der
  Selbstbehalt ist maximal 1000, richtig?» must not get a bar that seems to confirm it).

  ```json
  { "type": "jahr", "franchise": 1000, "max_selbstbehalt": 700, "max_selbst_bezahlt": 1700,
    "franchise_bisher": 450, "selbstbehalt_bisher": 0, "bisher_bezahlt": 450, "noch_offen": 1250,  // null when not said
    "beispiel": false, "kind": false }
  ```

- **`alter`** (route `explain`, children and adults both named, not about the hospital contribution or premiums): two explainer curves for the age groups,
  each with its **ordinary** Franchise (300 adults, 0 children; KVV Art. 103, KVG Art. 64 para. 4). These are
  age groups, not Franchises to choose between: the caller's own Franchise never enters this chart (G1).

  ```json
  { "type": "alter", "satz": 0.1,
    "erwachsene_franchise": 300, "erwachsene_max_selbstbehalt": 700, "erwachsene_kosten_bis_max": 7300, "erwachsene_max": 1000,
    "kinder_franchise": 0, "kinder_max_selbstbehalt": 350, "kinder_kosten_bis_max": 3500, "kinder_max": 350,
    "beispiel": true }
  ```

- **`mutterschaft`** (route `explain`, pregnancy or maternity and costs, not a premium-only question): a timeline of when cost sharing stops
  for general treatments: treatments until 31.12.2026 from week 13, treatments from 1.1.2027 from the first day,
  both until 8 weeks after birth (no retroactive effect); maternity services (check-ups, birth) are always free
  (KVG Art. 64 para. 7, `bag-mutterschaft`, `bag-kostenbeteiligung`). `geburt_woche` only places the birth on the
  timeline; the widget labels it «Geburt», never a week.

  ```json
  { "type": "mutterschaft", "befreit_ab_woche_bisher": 13, "befreit_ab_woche_neu": 1, "neue_regel_ab_jahr": 2027,
    "wochen_nach_geburt": 8, "geburt_woche": 40 }
  ```

Drawn by `frontend/src/app/chart-year.ts` (also inside the split card), `chart-age.ts` and
`chart-maternity.ts`. Manual test: `uv run python -m manual_tests.chart_scenarios`. Figma frames follow
(the Figma quota ran out on 5 Dec; built in code first, follow-up issue).

No chart (`null`): clarify, decline (`recommendation_redirect`), handover, medical, out of scope, other
explain questions, and any answer the post-checks or the fact check replaced with a template.
The `// comments` above are documentation only; the API sends plain JSON.

**Tests (CSS-86).** `tests/test_chart.py` checks that the bar, the `calculation` table and the text show the
same calculator numbers (four bills), that a `chart` the model puts into its JSON is replaced, that clarify,
decline, emergency, noise, nonsense and greetings get `null`, that a curve never carries two Franchises, and
that every chart value is a number, a flag or a fixed code word. The answer eval (`src/answer_eval.py`,
`chart_failures`) runs the same checks on every case: a wrong chart type for the route, a chart number that
differs from the calculator or the table, or a second Franchise fails the case. CSS-87 adds: the new types
only on `explain`; the year bar's maximum is Franchise + cap and its open amount adds up; the age curves carry
the ordinary Franchises only; the maternity timeline carries the weeks of the law; and none of the new
scenarios fires on the ten CSS questions or their transcripts, so their charts stay as before.

Answers are short: at most about 6 sentences before the calculation table. Plain words, no unexplained jargon, in the caller's language. **Swiss German input gets an answer in the same dialect** (decision 4 Dec, CSS: "talking the customer language"): Valais German in, Valais German out; not Bernese German and not standard German. Standard German only as a fallback when the dialect is not recognised. Amounts, legal terms and source titles stay exact.

> Source: CSS on Discord, 4 Dec 12:34. Measure dialect quality per dialect in the eval (V1/V2), because Apertus' written dialect may vary. See [resources.md](resources.md#css-clarifications-on-discord-4-dec-2026).

## 7. Text to speech (extra E4, built in CSS-70)

> **CSS clarification (4 Dec, 12:34):** text answers are enough; talking back is not required. Talking back in the caller's dialect with Apertus would be "Max Pro". An open-weights TTS model (e.g. Piper) is allowed as a supporting model (decision 4 Dec), but it speaks standard German, not the caller's dialect. ElevenLabs for talking back is not sovereign: if we show it, the pitch must recommend how CSS could do it sovereignly.

- **Model:** `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` (Apache-2.0, open weights, self-hosted), MLX build on the Mac, PyTorch in Docker; preset voice per language (`TTS_VOICE_DE/FR/IT/EN`). Listed in [arc42 §8.6](architecture/08-crosscutting-concepts.md#86-models-datasets-and-licences), decision AD12. ElevenLabs is not allowed at runtime.
- **No dialect voice** (Samuel, 4 Dec): Standard German, French and Italian only. No open dialect TTS has a usable licence (Piper SwissDial is CC BY-NC).
- **Interface:** `POST /api/tts {"text", "lang"}` streams a WAV (mono 16-bit, 24 kHz) sentence by sentence; the widget reads each answer aloud as soon as it is on screen (Samuel, 4 Dec), every bot answer has an "Anhören"/"Stopp" button to replay or stop it, and `stopAudio()` for barge-in (CSS-64). Stop cancels the synthesis on the server, so the next play starts at once. Code: `src/tts/`, `frontend/src/app/tts-player.ts`.
- **What is spoken:** `answer_text` only, plus the handover sentence. Sources and the calculation table stay on screen.
- **Numbers:** converted to words first (`src/tts/normalize.py`: "CHF 1'000" to "tausend Franken", "10 %" to "zehn Prozent", dates, years, phone numbers digit by digit); links and markdown are not read. Loan words are respelled so the German voice says them the German way ("Franchise" to "Franschiese", picked by Samuel 4 Dec). Checked by a round trip TTS -> STT on `data/synthetic_tts/answers.json`.
- **Language:** the language the answer is written in (German voice for German answers), French, Italian and English voices for those. An answer in Swiss German (`dialect: "gsw"`, §6) is not read aloud: its "Anhören" is greyed out with the reason "Vorlesen auf Mundart noch nicht verfügbar" (CSS-180).
- **Same voice on every play:** sampling with a fixed seed (`TTS_SEED`, 42) and temperature 0.3 (`TTS_TEMPERATURE`); at the model default 0.9 each play sounded like another speaker.
- **Tempo:** 1.15 times the model pace (`TTS_SPEED`), pitch unchanged (WSOLA time stretch, `src/tts/stretch.py`, streamed). The model ignores "speak faster" instructions (same length with and without, tested 4 Dec).
- **Guardrails apply before TTS:** only text that passed the guardrails ([guardrails.md](guardrails.md)) is spoken.

## 8. Acceptance criteria

| # | Criterion |
| --- | --- |
| A1 | All 10 test cases get the expected route (section 3) |
| A2 | Amounts for cases 2 and 9 are exactly CHF 300 + 70 = 370, and both sample bills match section 5 |
| A3 | Every `explain` and `calculate` answer has at least one source with a working URL |
| A4 | Case 7 contains no recommendation and does contain factors plus a next step |
| A5 | Cases 4 and 8 ask a targeted question instead of stating an amount |
| A6 | Case 10 declines the insurance number and points to a secure channel |
| A7 | No guardrail violation in the eval run (G1 to G14, [guardrails.md](guardrails.md)), judged by Apertus or another open-weights judge |
| A8 | Answer shown within about 8 s of the caller finishing (Stage 1 + Stage 2) |
