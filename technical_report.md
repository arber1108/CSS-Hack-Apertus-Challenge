# Technical report: CSS Voicebot, RemontadAI

A spoken-question assistant that explains cost sharing in Swiss basic health insurance
(Franchise, Selbstbehalt, annual cap) in the caller's own language, with sources, on Apertus v1.5.

- **Challenge partner:** CSS
- **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Event:** On-site Basel, Hack Apertus, 4 to 5 December 2026
- **Team:** RemontadAI: Alperen Yilmaz, Arber Ademaj, Marc Kühn, Piriyan Vijayanantha, Samuel Gutmans `(TODO: confirm names and spelling)`
- **Demo:** `TODO link to video`
- **Repository:** <https://github.com/arber1108/CSS-Hack-Apertus-Challenge>, commit `TODO final commit SHA`

This report follows the arc42 structure of [`docs/architecture/`](docs/architecture/README.md)
and summarises it. Each section names the arc42 section it condenses; details live there.

## 1. Summary and goals (arc42 §1)

Young insured people often learn how the deductible (Franchise) and the co-payment
(Selbstbehalt) interact only when the first bill arrives. Our prototype takes a spoken question
in Swiss German, French, Italian or English, transcribes it with an open-weights Swiss German Whisper
model, and lets **Apertus v1.5** decide how to respond and write the answer. Every answer is
text, cites official sources from a curated public corpus, and takes all amounts from a
deterministic Python calculator. The checked answer can also be read aloud by the open-weights
**Qwen3-TTS** in Standard German, French, Italian or English; the caller can interrupt it at any time. Every turn ends in one of five behaviours: `answer`, `clarify`,
`no_recommendation`, `handover` or `medical_referral` ([docs/domain.md](docs/domain.md)).

**Headline result:** on the 10 CSS test cases (text input), the full pipeline gave the expected
behaviour and passed the automatic checks in **10 of 10** cases in the last full quality run (5 Dec, commit `6dd6312`),
including the CHF 370 calculation, the clarifying questions (cases 4 and 8), the recommendation request
(case 7) and the personal-data handover (case 10); from the audio files the behaviour was right in 10 of 10.
On 137 synthetic text cases it passed **114 of 137** (behaviour right in 133), and **99 of the 111** cases that the
earlier run used (then 92 of 111, section 9).

The requirements R1 to R9 and their status are in [arc42 §1.1](docs/architecture/01-introduction-and-goals.md).
Ordered quality goals:

1. **Correct and grounded:** every factual sentence is backed by a cited source, every amount by the calculator.
2. **Safe within scope:** no recommendation of a deductible, model or insurer; no medical advice; no personal data.
3. **Understands the caller:** Swiss German dialects, French, Italian and English in; answer in the caller's language (English answers cite the German sources, AD17).
4. **Sovereign:** only Apertus and open-weights models at runtime, deployable on-premise or air-gapped.

## 2. Constraints and context (arc42 §2, §3)

The hard constraints ([arc42 §2](docs/architecture/02-architecture-constraints.md)):

- Apertus v1.5 (8B or 70B) does the core AI task; no other LLM, not even as a fallback.
- At runtime only open-weights supporting models; closed tools (ElevenLabs, coding assistants) only during development.
- Configuration through `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`; no confidential CSS data, no real customer data.

**System boundary.** The customer talks to a chat widget (voice or text). The backend runs
speech to text, guardrails, retrieval, the calculator and the checks locally. The **only**
network call at runtime is to the Apertus endpoint (during the hackathon: CSCS, via the Keera
Gateway in Switzerland). What crosses it is the transcribed question, the last five exchanges and
the retrieved source passages; detected personal data is replaced before the call.
Out of scope: choosing a deductible or insurer, medical or legal advice, access to the caller's
own bills or policy, login, and a spoken answer in dialect ([arc42 §3](docs/architecture/03-context-and-scope.md),
[docs/scope.md](docs/scope.md)).

## 3. Solution strategy and building blocks (arc42 §4, §5)

The strategy: **let Apertus understand and phrase, and let code decide what must be right.**
Rules that must hold even when the model drifts (no recommendation, no medical advice, no
personal data, no invented amount) are enforced in deterministic code before and after the model.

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

Full table and interfaces: [arc42 §5](docs/architecture/05-building-block-view.md).

## 4. Runtime: the four challenge scenarios (arc42 §6)

One turn ([docs/flow.md](docs/flow.md)): audio → Whisper → input pre-checks → Apertus 8B router →
retrieval + calculator → Apertus 70B answer → post-checks → answer with sources, or a fixed
template when the bot is not sure → optionally read aloud by Qwen3-TTS.

- **Sourced answer about the sample bill** (cases 2, 9): the 8B extracts Franchise 300, bill 1'000,
  nothing used yet; `calculate()` returns 300 + 10 % × 700 = **CHF 370** for the insured and
  630 for the insurer, with steps and assumptions; the 70B explains it and cites
  `bag-kostenbeteiligung` and `css-kostenbeteiligung`. The post-check C-NUM rejects any amount that is not
  from the calculator, a cited source or the caller.
- **Recommendation request** (case 7, "Welche Franchise söll ich näh?"): a deterministic rule and the
  router label `decline` lead to a brief with three neutral factors from BAG/Priminfo (premium
  savings, how often one sees a doctor, money set aside for costs) and a next step (the BAG
  Franchise calculator, CSS customer advice). C-REC blocks any choice of deductible.
- **Ambiguous request** (cases 4, 8): the router or the input rules (missing bill amount, invalid or
  contradicting Franchise) return `clarify`; the bot asks exactly one targeted question (C-CLAR). The
  widget sends the last five exchanges, so the answer to the question is used in the next turn.
- **Unanswerable or out of scope** (case 10, personal data): code, not the model, sets `handover`.
  The bot accepts no insurance number, names customer service and myCSS, and shows a summary to take
  along on screen. It forwards nothing. Medical emergencies get the CSS medical line and 144.

**Spoken answer and barge-in** (CSS-70, CSS-64). Once the text is on screen, the widget sends the same
checked text to `/api/tts`; the WAV streams back and the first sentence plays after about 0.3 s on the
Mac while the rest is still made. The voice is in the language of the answer (Standard German, French,
Italian or English; a Swiss German answer is read with the German voice). When the caller presses the microphone,
in the same click the widget silences the audio and aborts the request; the server sees the disconnect and
stops synthesising, so the next question never waits behind the old answer. The answer text stays on
screen and in the history. If TTS is off or fails, the widget stays silent and the text is unaffected.

## 5. Deployment and target architecture (arc42 §7)

**Target: a) on-premise and b) air-gapped, and therefore also c) sovereign Swiss cloud.**

The application knows the model only as an OpenAI-compatible endpoint. During the hackathon
that is Apertus at CSCS through the Keera Gateway (Swiss infrastructure). For on-premise or
air-gapped operation, Apertus v1.5 is served with vLLM (swiss-ai image
`ghcr.io/swiss-ai/vllm_apertus_1.5_release`) inside the organisation, and only `LLM_BASE_URL`
changes; no code changes. Everything else runs in one container: FastAPI backend, Whisper and
Qwen3-TTS weights baked into the image from a pinned Hugging Face revision with `HF_HUB_OFFLINE=1`, calculator,
knowledge base and widget. No CDN, no external fonts, no telemetry, no cloud AI API.

| Dependency | Build time | Runtime | Self-hostable |
| --- | --- | --- | --- |
| Apertus v1.5 8B / 70B | | endpoint (`LLM_BASE_URL`) | yes (vLLM, open weights) |
| `gcoli/whisper-large-v3-swiss-german-mit` | download from Hugging Face during `docker build` | local disk only | yes |
| `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` (spoken answers) | download from Hugging Face during `docker build` (pinned revision) | local disk only | yes |
| `BAAI/bge-m3` (only when the search index is used) | download, build index | local disk only | yes |
| Python packages, base images, Node (widget) | pulled/pinned during build | Python and ffmpeg in image | yes |
| Knowledge base `src/knowledge/` | fetched by `scripts/build_knowledge.py` | files in the image | yes |

**Measured** ([arc42 §7.5](docs/architecture/07-deployment-view.md#75-scaling-plan-css-39)): one CPU
container (4 vCPU) transcribes about 5 questions per minute (12 s per question); the answer step
handled 10 simultaneous callers with 0 errors and a median of 12.8 s. The server is stateless,
so it scales out behind a load balancer. CI builds and smoke-tests the image on every pull request
and publishes it to GHCR from `main` (AD7). The live demo runs natively on a Mac with MLX (STT and TTS
on the Metal GPU). In the container TTS runs on PyTorch CPU: it works, but far slower than real time, so
a CPU-only host should run with `TTS_ENABLED=0` or get a GPU.
`TODO: GPU sizing for a self-hosted Apertus 70B was not measured.`

## 6. Use of Apertus (arc42 §8.6, AD1, AD4, AD6)

- **Models:** `swiss-ai/Apertus-v1.5-70B` (gateway name `apertus-v1-5-70b`) and
  `swiss-ai/Apertus-v1.5-8B` (`apertus-v1-5-8b`), instruct variants; the thinking variants are not used
  (too slow, no tool calls).
- **How it is used:** inference and evaluation, three calls per answered turn:
  1. **Router (8B):** `structured_outputs` with a fixed `choice`, temperature 0, few-shot prompt
     (`src/router/prompt.json`), class probabilities from first-token logprobs.
  2. **Calculator inputs (8B):** extracts bill amount, Franchise and amounts already paid as JSON;
     the Python calculator computes.
  3. **Answer (70B):** writes the reply from a behaviour-specific brief, the retrieved sources and the
     calculator result (`src/prompts/answer.md`, `answer_correctness.md`), may return `not_covered`
     instead of guessing, and answers in the caller's language. A caller who writes Swiss German gets
     Swiss German fixed replies and answers (CSS-61, CSS-92); spoken Swiss German reaches this step as
     Standard German text and gets Standard German. An opt-in switch answers every German turn in Swiss
     German (AD21, off by default).
  4. **Eval only, fact check (70B or 8B):** checks each generated answer against its cited sources
     (AD9; not live because of latency).
- **Where it runs:** CSCS, through the Keera Gateway (`LLM_BASE_URL`), no quantisation or adapters
  on our side, no fine-tuning. Router and model choices were measured, not assumed: 8B and 70B both
  reach 96.9 % on 64 held-out router examples; the 8B is three times faster (131 vs 405 ms median), and
  its two costly misroutes are covered by the deterministic recommendation rule
  ([docs/router-evaluation.md](docs/router-evaluation.md)).

## 7. Safety, uncertainty and privacy (arc42 §8.1 to §8.4)

The rules G1 to G15 and their checks are in [docs/guardrails.md](docs/guardrails.md). In short:

- **No recommendation, no medical advice** (G1, G2): deterministic pre-checks before the router, the
  same rules in the prompt, and post-checks C-REC / C-MED after it. Recommendation requests still get
  neutral factors and a next step, not a blanket refusal.
- **Grounding** (G3, G4): no retrieved source means no factual answer. C-SRC checks that every cited ID
  exists and was retrieved; the UI shows title, link and retrieval date of each source.
- **Uncertainty** (G5, G13): the bot counts as "not sure" when there is no source, the router is not
  confident, calculator inputs are missing, the post-checks fail twice, or the model says `not_covered`.
  It then asks or says it has no reliable answer and names a channel; it never guesses past it.
  Every calculation states its assumptions (`src/certainty.py`, `src/safe_templates.py`).
- **No personal data, no stored conversation** (G6, AD10): the bot never asks for or repeats personal
  data; detected data is replaced before Apertus. The chat lives in the browser; the server keeps
  nothing and logs only route, check results, cited source IDs and latency, never the text.
- **Prompt injection:** caller text cannot change the rules; an L0 phrase list before the model, an output allowlist after it (C-ALLOW), tested with the adversarial cases A1 to A53 and the red-team run in [docs/security.md](docs/security.md).

## 8. Models, data and licences (arc42 §8.6)

**Models (every model used, development and runtime):**

| Model | Version | Role | Licence | Where it runs |
| --- | --- | --- | --- | --- |
| Apertus v1.5 70B | `apertus-v1-5-70b` (gateway) | **runtime:** answer generation; eval: fact-check judge | Apache-2.0 + Apertus Acceptable Use Policy | CSCS via Keera Gateway |
| Apertus v1.5 8B | `apertus-v1-5-8b` (gateway) | **runtime:** router, calculator-input extraction; eval: fact-check comparison | Apache-2.0 + AUP | CSCS via Keera Gateway |
| `gcoli/whisper-large-v3-swiss-german-mit` (fine-tune of `openai/whisper-large-v3`) | HF revision `c27284d` | **runtime:** speech to text (CTranslate2, faster-whisper) | MIT | local, in the container |
| `gcoli/whisper-large-v3-swiss-german-mit-mlx-q8` | HF repo as of 2026-12-04 | **runtime (Mac demo) and development:** speech to text, STT test CSS-9 | MIT | local, Apple Silicon |
| `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` | HF revision `85e237c` | **runtime:** reads the checked answer aloud (Standard German, French, Italian, English; no dialect voice), voice Serena, tempo 1.15, PyTorch on CPU in the container | Apache-2.0 | local, in the container |
| `mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-bf16` | HF revision `6415d95` | **runtime (Mac demo) and development:** text to speech, bake-off and round-trip test (CSS-70) | Apache-2.0 | local, Apple Silicon |
| `BAAI/bge-m3` | HF `BAAI/bge-m3` | **runtime (optional):** embeddings for the hybrid search | MIT | local |
| ElevenLabs text to speech | `TODO model/version` | **development only:** synthetic test audio (`data/synthetic_audio/`) | proprietary | ElevenLabs cloud, synthetic text only |
| Claude (Anthropic), via Claude Code | `claude-sonnet-5-5` (documentation update, 5 Dec); `TODO` other versions used by team members | **development only:** coding assistant, docs and tests | proprietary | Anthropic cloud, public repo content only |
| `TODO` other assistants used by team members | `TODO` | development only | | |

No closed model is part of the running system. Nothing personal was sent to any development tool.

**Data:**

| Data | Origin | Licence / terms | Personal data |
| --- | --- | --- | --- |
| 10 test audios + expected behaviour (`data/`) | CSS, challenge material | provided by CSS for the challenge | none (synthetic voices) |
| Synthetic bills (`data/synthetic_leistungsabrechnung*.pdf`) | CSS, challenge material | provided by CSS for the challenge | none (invented) |
| Knowledge base, 45 files (`src/knowledge/`): BAG, Priminfo, KVG/KVV, CSS public pages, 144 | public web pages, each with URL, retrieval date and hash | federal pages: free use with source; laws: not protected (URG Art. 5); CSS pages: public pages named by CSS as challenge sources `(TODO: confirm)` | none |
| 137 synthetic text cases, 275 edge cases, 53 adversarial cases, 194 router examples | written by the team | Apache-2.0 with the repo | none (invented) |
| Synthetic audio (`data/synthetic_audio/`) | team scripts, ElevenLabs voices | `TODO: ElevenLabs output terms` | none |

No human-subject data was collected and no real customer data was used.

## 9. Key decisions and evaluation (arc42 §9, §10)

The decisions (AD1 to AD25) are recorded in [arc42 §9](docs/architecture/09-architecture-decisions.md); the ones
that shape the system: 70B answers, 8B routes (AD1, AD6); a deterministic flow around one router call
(AD4); text answers in the caller's dialect, no closed TTS (AD2); Swiss German Whisper (AD3); nothing
stored on the server (AD10); spoken answers with the open-weights Qwen3-TTS in Standard German, French
and Italian, because the only open Swiss German voice is non-commercial and would need a second
dialect rewrite that could change amounts (AD12).

**Method.** The 10 CSS cases are the ground truth and a gate: `src.testset_router` fails if one breaks.
We score with CSS's own criteria V1 to V6 plus correctness and calculation
([docs/eval.md](docs/eval.md)), and each rule G1 to G14 on T1 to T10 and 53 adversarial cases.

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

## 10. Limitations and risks (arc42 §11)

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

## 11. Reproducibility

- **Hardware used:** Apple Silicon Macs (M2 Pro, M4) for development and the demo; Docker on `linux/amd64`, 4 vCPU, for the load test.
- **Runtime:** Python 3.12 with `uv` (locked in `uv.lock`), Node for the widget; Apertus via the Keera Gateway.
- **Seeds:** router and calculator-input calls run at temperature 0; answer generation is not seeded, so wording varies, while the checks and amounts are deterministic.
- **Setup:** copy `.env.example` to `.env` and set `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY` ([docs/setup-inference.md](docs/setup-inference.md)). Then:

```bash
uv sync
uv run pytest                                    # unit tests, no model calls
uv run python -m src.testset_router              # CSS gate: the 10 cases, exit 1 on a break
uv run python -m src.answer_eval                 # end to end, T1-T10 + 137 synthetic cases
uv run python -m src.guardrail_eval --pipeline src.answer:respond_for_eval
uv run uvicorn src.api.main:app --port 8000      # app at http://localhost:8000
docker compose up --build                        # same app as one container
```

- **Exact commit:** `TODO final commit SHA`.

## License

Creative Commons Attribution 4.0 (CC-BY-4.0) for this report; code under Apache-2.0 (`LICENSE`).
All HackApertus projects are open-sourced.

## References

- Challenge description: [challenge_description.md](challenge_description.md)
- Architecture (arc42): [docs/architecture/](docs/architecture/README.md); guardrails: [docs/guardrails.md](docs/guardrails.md); evaluation log: [docs/eval.md](docs/eval.md)
- Apertus v1.5: <https://huggingface.co/swiss-ai/Apertus-v1.5-70B>, <https://huggingface.co/swiss-ai/Apertus-v1.5-8B>
- Swiss German Whisper: <https://huggingface.co/gcoli/whisper-large-v3-swiss-german-mit>
- Qwen3-TTS: <https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice>
- bge-m3: <https://huggingface.co/BAAI/bge-m3>
- arc42 template, Hruschka and Starke, CC BY-SA 4.0: <https://arc42.org>
- Swiss Federal Office of Public Health (BAG) and Priminfo: sources listed with URL and date in `src/knowledge/`
