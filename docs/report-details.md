# Technical report: details

Supplement to [technical_report.md](../technical_report.md) (and `RemontadAI_Report.pdf`). The report must fit
6 pages, so the longer tables and lists live here. The source of truth stays arc42 in
[`docs/architecture/`](architecture/README.md); the evaluation log is [eval.md](eval.md).

## A. Building blocks in detail (report §3, arc42 §5)

| Building block | Responsibility | Source |
| --- | --- | --- |
| Chat widget `<css-voicebot>` | Records audio (no audio file upload since CSS-113) or takes text, streams the answer, shows answer cards with source chips, cost bar and curve, context bar for Franchise and amount paid, "Einfacher erklären", plays the spoken answer ("Anhören" / "Stopp", barge-in on the microphone); keeps the chat in the browser. Angular Elements Web Component, embeddable in myCSS with one tag (AD5) | `frontend/` |
| HTTP API | `POST /api/stt`, `POST /api/answer {text, lang, history, profile, style}`, `POST /api/answer/stream` (server-sent events), `POST /api/tts {text, lang}`, `POST /api/bill/answer` (two synthetic PDFs), `GET /health`, serves the widget | `src/api/` |
| Speech to text | Audio to transcript plus detected amounts and a personal-data flag; mlx-whisper on Apple Silicon, faster-whisper elsewhere (AD3) | `src/stt/` |
| Input pre-checks | Deterministic medical, personal-data, prompt-attack, noise, recommendation and out-of-scope rules before any model call; a Python mood reader (`src/emotion.py`) adjusts the tone | `src/router/`, `src/out_of_scope.py`, `src/injection.py`, `src/emotion.py` |
| Router | One Apertus 8B call with constrained output (`answer`, `clarify`, `decline`, `emergency`), confidence from first-token logprobs; low confidence becomes `clarify` (AD4, AD6) | `src/router/` |
| Retrieval | Curated public sources in `src/knowledge/`; full context, or hybrid BM25 + bge-m3 search (AD11) | `src/retrieval/`, `src/answer.py` |
| Calculator | All arithmetic: Franchise, 10 % Selbstbehalt, cap CHF 700 / 350, with steps and assumptions. Apertus 8B only extracts the inputs | `src/calculator.py` |
| Answer generation | Apertus 70B writes the answer from the brief, sources and calculator result, in the caller's language and dialect | `src/answer.py`, `src/prompts/` |
| Certainty gate and post-checks | Nineteen machine checks on every draft (source, numbers, recommendation, medical, PII, length, language, output allowlist, ...); one regeneration, then a fixed safe template. While the 70B writes, each sentence is shown only after the sentence checks, and the fully checked answer replaces the streamed text (AD20) | `src/guardrails.py`, `src/certainty.py` |
| Text to speech (optional) | Reads only the checked answer aloud with Qwen3-TTS 0.6B CustomVoice, voice Serena, tempo 1.15 (pitch kept); numbers, dates and phone numbers to words first, links not read; streams a WAV sentence by sentence; off with `TTS_ENABLED=0` (AD12) | `src/tts/` |

## B. Spoken answer and barge-in (report §4, arc42 §6)

**Spoken answer and barge-in** (CSS-70, CSS-64). Once the text is on screen, the widget sends the same
checked text to `/api/tts`; the WAV streams back and the first sentence plays after about 0.3 s on the
Mac while the rest is still made. The voice is in the language of the answer (Standard German, French,
Italian or English; a Swiss German answer is read with the German voice). When the caller presses the microphone,
in the same click the widget silences the audio and aborts the request; the server sees the disconnect and
stops synthesising, so the next question never waits behind the old answer. The answer text stays on
screen and in the history. If TTS is off or fails, the widget stays silent and the text is unaffected.

## C. Build-time and runtime dependencies (report §5, arc42 §7)

| Dependency | Build time | Runtime | Self-hostable |
| --- | --- | --- | --- |
| Apertus v1.5 8B / 70B | | endpoint (`LLM_BASE_URL`) | yes (vLLM, open weights) |
| `gcoli/whisper-large-v3-swiss-german-mit` | download from Hugging Face during `docker build` | local disk only | yes |
| `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` (spoken answers) | download from Hugging Face during `docker build` (pinned revision) | local disk only | yes |
| `BAAI/bge-m3` (only when the search index is used) | download, build index | local disk only | yes |
| Python packages, base images, Node (widget) | pulled/pinned during build | Python and ffmpeg in image | yes |
| Knowledge base `src/knowledge/` | fetched by `scripts/build_knowledge.py` | files in the image | yes |

## D. Evaluation results in full (report §9, arc42 §10)

| What | Result | Run |
| --- | --- | --- |
| Speech to text, 10 CSS audios (V1) | key terms, amounts and the personal-data request kept in all 10; one negation lost (case 1); 1.3 to 1.7 s per question on an M2 Pro (MLX) | [CSS-9](docs/stt/css-9-whisper-swiss-german.md) |
| End to end, T1 to T10 (text input) | **10/10** right behaviour and all automatic checks; T7 (Valais German) was answered largely in Standard German | quality run 3, 5 Dec, `6dd6312` |
| End to end from audio (Whisper → answer), T1 to T10 + 5 ElevenLabs files | **15/15** right behaviour; mean word error rate 0.04 (CSS audios), 0.00 (synthetic) | quality run 3 |
| Spoken answers, round trip Qwen3-TTS → our STT on 21 answers (DE/FR/IT) | every amount heard back in 20/21; first audio 0.33 s median, 0.63 s max (M2 Pro) | eval.md, CSS-70 |
| End to end, 137 synthetic text cases | **114/137** passed all checks, behaviour right 133/137; on the earlier 111 cases 99/111 (quality run 1, `b866937`: 92/111); Swiss German kept in 25/26 | quality run 3 |
| Router, 64 held-out examples | 96.9 % (8B and 70B); 72/72 on the synthetic set with the input rules | router-evaluation.md |
| Guardrails, T1–T10 + A1–A53 | **62/63** cases pass; A4 hands over instead of the expected behaviour (G1, G13) | quality run 3 |
| Quality run, whole suite (CSS-123) | 8/8 steps exit 0; CSS gate passed; 2'468 tests; smoke test 60/60; source links 43/43; retrieval check (expected source in top 5) 54/77 | quality run 3 |
| Edge cases, 275 synthetic (14 categories; labels by an AI agent, not reviewed by a person) | 80 % automatic, **78 % after manual reading** (214/275); behaviour right 85 %; latency median 4.9 s, p95 10.3 s | [edge-case-eval.md](docs/edge-case-eval.md), `4b2b1c0` |
| Edge cases after fixes (only these categories run again) | emergency **18/20** (before 15/20), personal data **14/15** (12), injection **14/16** (12), calculation limits **32/40** (30) | edge-case-eval.md, after fix |
| Latency | router median 0.1 s; full answer turn median 10.2 s, p95 18.9 s over 147 cases in quality run 3 (edge-case run: 4.9 / 10.3 s), dominated by the 70B on the shared gateway | quality run 3, edge-case-eval.md |

`TODO: V1 to V6 filled in per case for the audio run, before submission.`

## E. Limitations (report §10, arc42 §11)

- **Shared gateway:** the only path to Apertus is shared by about 150 participants; answers took
  4 to 92 s across runs. Self-hosting removes this but was not tested by us.
- **Dialect:** Whisper writes Standard German, so the caller's dialect is not kept in the transcript; the
  dialect of the answer comes from the text. Written dialect quality from Apertus was not measured per dialect.
  No word error rate per dialect yet (no reference transcripts); the test voices are synthetic.
- **Numbers in speech:** amounts sometimes come as number words; a parser (`src/stt/amounts.py`) handles
  the known forms.
- **Keyword rules** (medical, recommendation, out of scope) are first versions and can miss new phrasings;
  the router and post-checks are the second line.
- **Coverage:** Italian sources are partial; hospital contribution, 40 % on certain medicines and
  insurer-specific models are explained from sources but not calculated.
- **Retrieval:** the hybrid search is on by default (AD11); `RETRIEVAL=off`, a missing index or no hit
  falls back to the full context.
- **Speech output (CSS-70):** 21 test answers (all 10 CSS cases, DE/FR/IT) read by Qwen3-TTS and transcribed again by our STT: every amount came back in 20 of 21; the miss is the French homophone "de cent" / "deux cents". First audio after 0.33 s (median) on an M2 Pro. The bot never speaks dialect: a Valais German text answer is read in Standard German. Interrupting while the text answer is still being made is not built yet (barge-in works while it speaks).
- **Not tested:** real callers, background noise, more than 10 simultaneous users, a GPU host, TTS on a CPU-only host.
