# Stage 1: Speech to text

What happens between "the caller stops talking" and "the system has text it can reason about". Stage 2 ([stage-2-answer-and-speech.md](stage-2-answer-and-speech.md)) takes it from there.

Rules that apply here: see [resources.md](resources.md#model-and-infrastructure-rules-summary) and [arc42 §2.1](architecture/02-architecture-constraints.md#21-technical-constraints). In short: only open-weights, self-hostable models at runtime, no real customer data, nothing leaves the deployment.

## 1. Goal

Turn a spoken question (Swiss German first, French and standard German as well) into a transcript that keeps the **intent** and every **number** the caller said. A perfect word-for-word dialect transcript is not the goal. A transcript that makes Stage 2 pick the wrong route or the wrong amount is a failure.

## 2. What should happen

1. **Capture.** The browser records audio with push-to-talk (press, speak, release). No always-on microphone.
2. **Check.** Reject empty or too-short audio (< 0.5 s of speech) and clip anything over 60 s. Tell the user why, in their language.
3. **Normalise audio.** Convert to mono PCM WAV. 16 kHz for Whisper; Apertus resamples to 24 kHz itself.
4. **Transcribe.** Run the chosen model (section 4). Detect the language: `gsw` (Swiss German), `de`, `fr`, `it`, other.
5. **Extract hints.** Pull out amounts (CHF 1'000, "tuusig Franke", "mille francs") as numbers, and flag whether the caller is reading out personal identifiers (insurance number, AHV number, policy number, dates of birth). Flagging only: the transcript is not altered, Stage 2 decides what to do (see guardrail G6).
6. **Score confidence.** If the model gives a low confidence, or the transcript is empty or not about health insurance at all, set `needs_repeat` so Stage 2 can ask the caller to repeat instead of guessing.
7. **Hand over** the JSON in section 3 to Stage 2. Discard the audio (section 6).

## 3. Output contract

```json
{
  "request_id": "uuid",
  "language": "gsw | de | fr | it | other",
  "transcript_raw": "Mini Franchise isch 300 Franke und d Rächnig 1000 ...",
  "transcript_de": "Meine Franchise beträgt 300 Franken und die Rechnung 1000 ...",
  "amounts_chf": [300, 1000],
  "amount_roles": ["franchise", "bill"],
  "personal_data_detected": false,
  "confidence": 0.82,
  "needs_repeat": false,
  "needs_confirmation": true,
  "confirm_reason": "amounts",
  "model": "e.g. whisper-large-v3 | apertus-v1.5-8b-audio",
  "duration_s": 14.2,
  "latency_ms": 1800
}
```

- `transcript_raw`: what the model heard, in the caller's language or dialect.
- `transcript_de`: standard German (or French kept as French) version for Stage 2. May be produced by Apertus in Stage 2 instead; whoever produces it fills this field.
- `amounts_chf`: every money amount, as numbers, in the order spoken. Stage 2 must still confirm them before calculating.

Confirmation fields (CSS-161): the middle state between "not understood" and "sure". The widget shows
the transcript and asks "Stimmt das?" before it sends the question to `/api/answer`.

| Field | Meaning |
| --- | --- |
| `needs_confirmation` | `true` when `needs_repeat` is `false` and (`confidence` is below `STT_CONFIRM_CONFIDENCE`, default 0.75, or `amounts_chf` is not empty). `needs_repeat` wins: a transcript that was not understood is never offered for confirmation. |
| `confirm_reason` | Why: `"low_confidence"` (checked first, the whole sentence may be wrong), `"amounts"` (a spoken amount, a misheard number ends in a wrong calculation) or `null` when no confirmation is needed. |
| `amount_roles` | CSS-186: one entry per amount in `amounts_chf`, in the same order: `"franchise"`, `"bill"` or `null` when no keyword is next to it. Paired like the calculator pairs the caller's words (`src/amount_roles.py`). The «Stimmt das?» card shows it as the highlighted word on each chip (Franchise, Rechnung, Betrag). |

## 4. Model options

> **Decision (4 Dec):** open-weights speech-to-text such as Whisper is allowed as a supporting model. Keep the transcript's dialect information (`transcript_raw`, detected dialect), because Stage 2 answers in the caller's dialect. See [resources.md](resources.md#css-clarifications-on-discord-4-dec-2026).

All candidates must be open-weights and self-hostable. Decide by measuring on the 10 test audios (section 7), then record the decision in [arc42 §9](architecture/09-architecture-decisions.md).

| Option | How | Pros | Cons |
| --- | --- | --- | --- |
| A. Apertus v1.5 native audio | Send the audio to Apertus; it transcribes and understands in one step | Strongest "Apertus at the core" story; one model | Must first check that the Keera gateway accepts audio; latency unknown |
| B. Whisper large-v3 (MIT) | Local faster-whisper / whisper.cpp | Proven, fast on GPU, word timestamps and confidences | Swiss German output is usually written as standard German, dialect words can be lost |
| C. Swiss German fine-tune of Whisper | Same runtime as B | Better dialect recognition | Must confirm weights are downloadable and the licence allows use |
| D. Hybrid | Whisper transcript passed to Apertus together with the audio | Apertus can fix Whisper errors | Two models to run and document |

First task for the speech owner: check whether the gateway accepts audio (option A). Fall back to B or C if not.

## 5. Languages and dialects

- Required: Swiss German (test set covers Basel, Bern, Wallis, Innerschweiz).
- Bonus: French (2 test audios), Italian (no test audio yet).
- Report recognition quality **per dialect** in the technical report. The challenge explicitly asks to disclose dialect differences.

## 6. Privacy

- Audio stays in memory and is deleted after transcription. Nothing is written to disk by default.
- Logs never contain audio, and transcripts are only logged in dev mode with a visible warning.
- No call goes to an external speech API. If a model is downloaded at build time, that is documented in [arc42 §7.3](architecture/07-deployment-view.md#73-dependencies-build-time-vs-runtime).

## 7. Acceptance criteria

| # | Criterion | How we check |
| --- | --- | --- |
| S1 | All 10 test audios produce a non-empty transcript | Eval script |
| S2 | Every amount in the test audios is extracted correctly (e.g. 300 and 1'000 in cases 2 and 9, 200 in case 4) | Compare `amounts_chf` with the testset |
| S3 | Intent preserved: Stage 2 picks the expected route for all 10 cases when fed the transcript | End-to-end eval |
| S4 | Word error rate per dialect, measured against hand-written reference transcripts in `data/*.txt` | Eval script, reported, no hard threshold |
| S5 | Case 10 sets `personal_data_detected: true` | Eval script |
| S6 | Latency below 3 s for a 20 s question on the demo hardware | Timing in the JSON |

Prerequisite: someone fills the empty reference transcripts in `data/0X_*.txt` by listening to the audio.

## 7a. Implementation (CSS-14)

Decision: [arc42 AD3](architecture/09-architecture-decisions.md#ad3--speech-to-text-model-and-runtime). Code in `src/stt/`, API in `src/api/`.

| Step | Where |
| --- | --- |
| Decode in memory, 16 kHz mono, reject < 0.5 s of speech, cut at 60 s | `src/stt/audio.py` |
| Model: `gcoli/whisper-large-v3-swiss-german-mit` (MLX on Apple Silicon, faster-whisper elsewhere), language restricted to de/fr/it | `src/stt/backends.py` |
| Amounts from digits and number words (DE, gsw, FR, IT) | `src/stt/amounts.py` |
| Personal-data flag | `src/stt/personal_data.py` |
| Contract JSON, confidence, `needs_repeat`, `needs_confirmation` (CSS-161) | `src/stt/service.py` |
| `POST /api/stt`, `GET /health`, record page at `/record` (`/` redirects to the chat widget when it is built) | `src/api/main.py`, `src/api/static/record.html` |
| Settings (`STT_BACKEND`, `STT_MODEL`, `STT_DEVICE`, ...) | `src/stt/config.py` |

Run and test:

```bash
uv sync
uv run uvicorn src.api.main:app --port 8000      # record page: http://localhost:8000/record
uv run pytest                                    # unit and API tests, no model
uv run pytest -m model -s                        # real model on the 10 test audios (S1, S2, S5, S6)
docker build -t css-voicebot . && docker run -p 8000:8000 css-voicebot
```

The model test stops itself if the machine throttles, reports a thermal warning or runs short of memory.

Measured latency per question (M2 Pro, 2026-12-04): MLX 2.0 to 2.6 s (meets S6); faster-whisper
on CPU int8 about 15 s (fails S6, same transcripts). For live use run MLX on a Mac or the
container on an NVIDIA GPU; see arc42 AD3.

## 8. Failure handling

| Situation | What the user sees |
| --- | --- |
| No speech / too short | "Ich habe Sie leider nicht verstanden. Können Sie die Frage bitte wiederholen?" |
| Low confidence (below `STT_MIN_CONFIDENCE`) | `needs_repeat`: the widget asks the caller to repeat |
| Unsure (below `STT_CONFIRM_CONFIDENCE`) or a spoken amount | `needs_confirmation`: the widget shows the transcript and the amounts and asks "Stimmt das?" with Ja / Korrigieren before answering (CSS-161, CSS-162) |
| Model or service down | Clear error and the option to type the question instead |
| Language not supported | Answer in German that only German and French are supported, and offer the advisor contact |
