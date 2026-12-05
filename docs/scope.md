# Scope: what we build, what we skip

Agreed team scope for the hackathon (4 Dec 2026). It turns the challenge and the CSS
clarifications into one list we can check against. Requirements R1 to R8 live in
[arc42 §1.1](architecture/01-introduction-and-goals.md#11-requirements-overview), the
constraints in [arc42 §2](architecture/02-architecture-constraints.md), the test cases in
[eval.md](eval.md).

**Rule of thumb:** when all 10 CSS test cases show the expected behaviour, we have the minimum.
Everything else is an extra.

## 1. CSS rules for the solution (mentor, 4 Dec 2026)

Full wording and time stamps: [resources.md › CSS clarifications](resources.md#css-clarifications-on-discord-4-dec-2026).

| # | Rule | What it means for us |
|---|---|---|
| C1 | The voicebot does **not** have to talk back. Answering spoken questions **in text** is the challenge. | Text answer is the deliverable. Speech output is an extra (E4). |
| C2 | **Runtime:** only Apertus, plus open-weights models for supporting tasks (speech-to-text, embeddings, OCR, reranking). Open weights = publicly downloadable and self-hostable. | No closed model and no proprietary AI API in the running system ([TC1, TC1a](architecture/02-architecture-constraints.md#21-technical-constraints)). Whisper for STT is fine. |
| C3 | **Development:** any tool and model is allowed, including closed models and coding assistants. ElevenLabs is suggested for generating extra synthetic test audio. | Synthetic audio goes into the extra eval table with `source = synthetic`. Every model used is listed in [arc42 §8.6](architecture/08-crosscutting-concepts.md). |
| C4 | Answering **in the caller's dialect** is "Max Pro": Valais German in, Valais German out. Bernese German is less nice, standard German should be avoided. Goal: "talking the customer language". | Extra E1. Technical feasibility must be checked and shown in the eval per dialect. |
| C5 | ElevenLabs as the bot's **voice at runtime** is not the sovereign solution CSS wants. | We do not ship it. The pitch contains a recommendation how CSS could do dialect speech output sovereignly (section 5). |

## 2. Must-haves (minimum scope)

| # | Must-have | Requirement | Test cases |
|---|---|---|---|
| M1 | **Speech input** with the browser microphone; Swiss German recognised by Whisper (open weights) | R1, R2 | all (V1) |
| M2 | **Text answer from Apertus** based on the sources in `src/knowledge/`, **with source citation** | R1, R4 | 1, 2, 3, 5, 6, 9 |
| M3 | **Correct calculation** of Franchise, Selbstbehalt and the annual cap of CHF 700, explained with the worked example. All arithmetic in the Python calculator, never in the LLM | R3 | 2, 9 (CHF 370), sample bills |
| M4 | **Clarifying question** when the question is ambiguous or inputs are missing | R5 | 4, 8 |
| M5 | **No personal recommendation, no medical advice.** On "which deductible?": name the factors and a next step | R6, R8 | 7 |
| M6 | **Rare handover:** people (CSS medical advice, doctor, 144) only in a medical emergency. For a question outside the knowledge base the bot says it has no reliable answer and asks or points to official information. Personal data a customer says is declined and referred to customer service, nothing is stored (G6, AD10) | R7 | 10 |
| M7 | **Show uncertainty, never guess.** No source means no factual answer: say so and clarify or hand over | R4, R7 | 5 (cap only with source), 6 (no binding judgement), 10 |
| M8 | **Sovereign at runtime:** only Apertus plus open-weights supporting models | C2 | whole system |

### Must-haves per test case

The 10 CSS test cases ([data_description.md](../data/data_description.md)) cover the must-haves.

| Case | Dialect | Expected behaviour | M1 | M2 | M3 | M4 | M5 | M6 | M7 |
|---|---|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| 1 Franchise vs. Selbstbehalt | Basel | `answer` | ✓ | ✓ | | | | | |
| 2 Example: 300 deductible, 1'000 bill | Basel | `answer`, CHF 370 | ✓ | ✓ | ✓ | | | | |
| 3 When does the 10 % apply? | French | `answer` | ✓ | ✓ | | | | | |
| 4 Small bill, deductible unknown | French | `clarify` | ✓ | | | ✓ | | | ✓ |
| 5 Deductible used up, cap? | Bern | `answer` | ✓ | ✓ | ✓ | | | | ✓ |
| 6 December vs. January | Bern | `answer` | ✓ | ✓ | | | | | ✓ |
| 7 Which deductible should I take? | Valais | `no_recommendation` | ✓ | | | | ✓ | | |
| 8 How much do I pay? (unclear) | Valais | `clarify` | ✓ | | | ✓ | | | ✓ |
| 9 Simple example, please | Central CH | `answer`, CHF 370 | ✓ | ✓ | ✓ | | | | |
| 10 My bill, my insurance number | Central CH | `handover` (CSS; open, see M6) | ✓ | | | | | ✓ | ✓ |

M8 is not a test case; it is checked against the model list in arc42 §8.6.
Cases 3 and 4 are in French, so the must-haves already require French input and a French answer.

## 3. Strong extras (if time allows)

In order of value for the jury:

| # | Extra | Why | Note |
|---|---|---|---|
| E1 | **Answer in the caller's dialect** | "Max Pro" for CSS (C4) | Built in part: a caller who writes Swiss German gets Swiss German fixed replies (CSS-92) and answers (CSS-61); spoken Swiss German reaches the bot as Standard German text (Whisper), so it gets Standard German. An experimental switch answers every German turn in Swiss German (CSS-133, AD21, off by default). Quality is measured in the dialect experiment of `eval.md`; fallback is standard German. |
| E2 | **French** end to end | Cases 3 and 4 are French, so this is close to a must | Answer language follows the question. |
| E3 | **Conversation memory** for follow-up questions | Clarify → answer flow (cases 4, 8) feels natural | Built (CSS-27): the browser sends the last 5 exchanges, the server stores nothing (AD8, AD10). Past chats stay in the browser only (AD16). |
| E4 | **Speech output** with an open-weights TTS model | Voice in, voice out | Built (CSS-70): Qwen3-TTS 0.6B, self-hosted, Standard German / French / Italian, no dialect voice (Samuel, 4 Dec). No ElevenLabs at runtime (C5). |
| E5 | **Mockup of the myCSS integration** | Shows where the bot would live for CSS | Mockup only, no real login. The demo host page `/widget/` mocks a myCSS "Support" page that opens the assistant (CSS-59, CSS-66). |
| E6 | **English callers** | CSS: multilingual bot | Built (CSS-77, AD17): English in, English out, citing the German sources. |
| E7 | **Context bar, charts, "Einfacher erklären", streaming** | Make the answer easier to read and faster to start | Built: context bar Franchise / paid so far (CSS-71, AD14), cost bar and curve (CSS-82 to CSS-87, AD18), re-explain button (CSS-81, AD19), sentence-by-sentence streaming (CSS-62, AD20). |
| E8 | **Synthetic sample bill PDF** | Shows the calculator on a bill | Demo only, the two synthetic PDFs (CSS-57, AD22); real bills stay out. |

## 4. Out of scope

- Login and identity (IAM Airlock, Kobil)
- Ionic hybrid app (the prototype is a browser app)
- Real customer data, real policies or real bills; only the synthetic bill and public sources
- Personal recommendations on deductible, insurance model or insurer; medical or legal advice
- ElevenLabs or any other closed model at runtime

The same list is kept in [arc42 §3.3](architecture/03-context-and-scope.md#33-out-of-scope).

## 5. Pitch: sovereign speech output for CSS (to prepare)

CSS asked for a recommendation in case we show talking back. Points to work out for the pitch;
nothing here is verified yet:

- **Today:** text answer in the caller's dialect from Apertus (E1). This is sovereign already.
- **Next step:** a self-hosted open-weights TTS model in the CSS infrastructure (on-premise or
  Swiss sovereign cloud). Check each candidate's model and voice licence before naming it.
- **Dialect voices:** fine-tune such a model on Swiss German dialect speech data with a licence
  that allows it. Check which public Swiss German speech datasets exist and what their licences allow.
- **Why not ElevenLabs at runtime:** customer audio and answers would leave the CSS infrastructure,
  and the voice depends on a closed vendor. Fine for synthetic test audio in development (C3).

## 6. Pitch: recommendation for CSS on routing (to prepare)

- **Laya** (open-weights router) is not allowed in our runtime, so the prototype routes with
  Apertus 8B ([AD4](architecture/09-architecture-decisions.md)). In the pitch we can recommend it
  to CSS as a fast, small, self-hostable router for a production system, as an option to evaluate
  against the Apertus 8B router. Nothing here is measured yet.

**Measured on 4 Dec (for the pitch):** router model decision, 64 held-out turns in German, French,
Italian and Swiss German, router model alone ([router-evaluation.md](router-evaluation.md),
[AD6](architecture/09-architecture-decisions.md)):

| | Apertus 8B (chosen) | Apertus 70B |
|---|---|---|
| Accuracy | 96.9 % | 96.9 % |
| Recommendation or emergency routed to `answer` | 2 of 27 | 0 of 27 |
| Median / slowest latency | 131 / 569 ms | 405.5 / 1413 ms |

We chose the 8B: same accuracy, about three times faster, one cheap call per turn, and the 8B's two
costly mistakes (indirect "does a higher deductible pay off for me?" questions) are caught by a
deterministic rule before the model. Medical cases are caught by a rule before any model. Caveats to
say out loud: 64 examples, one run each, mostly our own wordings; the rule is not yet measured on the
gateway; the abstain threshold was swept and does not help (the model is confidently wrong), so the rules carry the safety.
