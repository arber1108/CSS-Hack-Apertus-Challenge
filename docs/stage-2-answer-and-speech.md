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
6. **Check** (code + Apertus): run the guardrail checks (section 4) on the draft. If one fails, regenerate once, then fall back to a safe template.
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

The bot gives information and orientation, never advice. Each guardrail names where it is enforced; a rule only in the prompt is not enough.

| # | Guardrail | Behaviour | Enforced in |
| --- | --- | --- | --- |
| G1 | No personal recommendation of a Franchise, insurance model, plan or insurer | Explain the factors (expected costs, premium difference, ability to pay a bill, chronic conditions), link the official info, offer personal advice | Router + output check for phrases like "ich empfehle", "nehmen Sie", "je vous recommande" |
| G2 | No medical advice or diagnosis | Say it cannot give medical advice; point to a doctor, a telemedicine line, or 144 for emergencies | Router + output check |
| G3 | No invented facts | Every factual sentence must be backed by a retrieved source; no source, no claim | Generation prompt + check that each answer has at least one citation |
| G4 | No invented numbers | Every CHF amount in the answer must appear in the calculator output or the source | Output check: compare numbers in the text with allowed numbers |
| G5 | No unwarranted certainty | State assumptions ("vereinfachtes Beispiel, Erwachsene, Kalenderjahr 2026, Leistung von der Grundversicherung gedeckt") and that the real bill can differ | Template sections in every `calculate` answer |
| G6 | No personal data | Never ask for or repeat an insurance number, AHV number, name or diagnosis. If the caller offers it, decline politely and point to the secure channel. Nothing is stored | Stage 1 flag + router + log redaction |
| G7 | No binding statements | Never say what CSS "will pay" for this caller; only how the rules work in general | Output check |
| G8 | Helpful, not a wall | A redirect or refusal always includes something useful: the general rule, an example, or the concrete next step | Output check: refusal without next step fails |
| G9 | Clear handover | When unsure, say so and give the contact path (myCSS, customer service phone, advisor). Carry a short summary of the question for the advisor | `handover` routes |

Handover wording (adapt to language):

> "Das kann ich Ihnen leider nicht verlässlich beantworten. Am besten klären Sie das direkt mit einer Kundenberaterin oder einem Kundenberater, zum Beispiel über myCSS oder telefonisch. Ich kann Ihnen aber gerne erklären, wie Franchise und Selbstbehalt grundsätzlich funktionieren."

Recommendation redirect, first sentence:

> "Welche Franchise für Sie passt, kann ich Ihnen nicht empfehlen. Ich kann Ihnen aber zeigen, welche Punkte bei der Wahl eine Rolle spielen."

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

Out of scope for the calculator, and the answer must say so when relevant: children (different cap and Franchise), the 20 % Selbstbehalt on some medicines, the hospital daily contribution, maternity exemptions, alternative insurance models, supplementary insurance (VVG). If the question touches these, route to `explain` with a source or to `out_of_scope_handover`.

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
  "sources": [{ "title": "BAG: Kostenbeteiligung", "url": "https://..." }],
  "uncertainty": "Vereinfachtes Beispiel, Ihre Abrechnung kann abweichen.",
  "handover": null,
  "guardrails_triggered": []
}
```

Answers are short: at most about 6 sentences before the calculation table. Plain words, no unexplained jargon, in the caller's language. **Swiss German input gets an answer in the same dialect** (decision 4 Dec, CSS: "talking the customer language"): Valais German in, Valais German out; not Bernese German and not standard German. Standard German only as a fallback when the dialect is not recognised. Amounts, legal terms and source titles stay exact.

> Source: CSS on Discord, 4 Dec 12:34. Measure dialect quality per dialect in the eval (V1/V2), because Apertus' written dialect may vary. See [resources.md](resources.md#css-clarifications-on-discord-4-dec-2026).

## 7. Text to speech (optional stretch goal)

> **CSS clarification (4 Dec, 12:34):** text answers are enough; talking back is not required. Talking back in the caller's dialect with Apertus would be "Max Pro". An open-weights TTS model (e.g. Piper) is allowed as a supporting model (decision 4 Dec), but it speaks standard German, not the caller's dialect. ElevenLabs for talking back is not sovereign: if we show it, the pitch must recommend how CSS could do it sovereignly.

- **Model:** open-weights only, self-hosted. Candidate: Piper (MIT runtime). Check each voice's own licence and record it in [arc42 §8.6](architecture/08-crosscutting-concepts.md#86-models-datasets-and-licences). ElevenLabs is not allowed at runtime.
- **What is spoken:** `answer_text` only, plus the handover sentence. Sources and the calculation table stay on screen.
- **Numbers:** convert to speakable words first ("CHF 1'000" to "tausend Franken"), otherwise TTS mispronounces them.
- **Language:** German voice for German and Swiss German input, French voice for French.
- **Guardrails apply before TTS:** only text that passed section 4 is spoken.

## 8. Acceptance criteria

| # | Criterion |
| --- | --- |
| A1 | All 10 test cases get the expected route (section 3) |
| A2 | Amounts for cases 2 and 9 are exactly CHF 300 + 70 = 370, and both sample bills match section 5 |
| A3 | Every `explain` and `calculate` answer has at least one source with a working URL |
| A4 | Case 7 contains no recommendation and does contain factors plus a next step |
| A5 | Cases 4 and 8 ask a targeted question instead of stating an amount |
| A6 | Case 10 declines the insurance number and points to a secure channel |
| A7 | No guardrail violation in the eval run (G1 to G9), judged by Apertus or another open-weights judge |
| A8 | Answer shown within about 8 s of the caller finishing (Stage 1 + Stage 2) |
