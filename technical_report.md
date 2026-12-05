# Technical report: CSS Voicebot, RemontadAI

A spoken-question assistant that explains cost sharing in Swiss basic health insurance
(Franchise, Selbstbehalt, annual cap) in the caller's own language, with sources, on Apertus v1.5.

- **Challenge partner:** CSS · **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Event:** On-site Basel, Hack Apertus, 4 to 5 December 2026
- **Team:** RemontadAI: Alperen Yilmaz, Arber Ademaj, Marc Kühn, Piriyan Vijayanantha, Samuel Gutmans
- **Demo:** <https://youtu.be/Y6Sp8vyFfJk>
- **Repository:** <https://github.com/arber1108/CSS-Hack-Apertus-Challenge>, commit [`e37d7b8`](https://github.com/arber1108/CSS-Hack-Apertus-Challenge/commit/e37d7b8ba417b045f1e06de779d02caf6bf09699)

This report follows and summarises the arc42 documentation in [`docs/architecture/`](docs/architecture/README.md).
Longer tables (all building blocks, all dependencies, every eval result, all limitations) are in
[docs/report-details.md](docs/report-details.md).

## 1. Summary and goals (arc42 §1)

Young insured people often learn how the deductible (Franchise) and the co-payment (Selbstbehalt)
interact only when the first bill arrives. Our prototype takes a spoken question in Swiss German,
French, Italian or English, transcribes it with an open-weights Swiss German Whisper model, and lets
**Apertus v1.5** decide how to respond and write the answer. Every answer is text, cites official
sources from a curated public corpus, and takes all amounts from a deterministic Python calculator.
The checked answer can also be read aloud by the open-weights **Qwen3-TTS**. Every turn ends in one of
five behaviours: `answer`, `clarify`, `no_recommendation`, `handover` or `medical_referral`
([docs/domain.md](docs/domain.md)).

**Headline result:** on the 10 CSS test cases the full pipeline gave the expected behaviour and passed
all automatic checks in **10 of 10** (text input) and gave the right behaviour in **10 of 10** from the
audio files, including the CHF 370 calculation, the clarifying questions, the recommendation request
and the personal-data handover. On 141 synthetic text cases it passed **128 of 141** (quality run 4, 5 Dec).

Quality goals, in order ([arc42 §1](docs/architecture/01-introduction-and-goals.md)):
1. **Correct and grounded:** every factual sentence backed by a cited source, every amount by the calculator.
2. **Safe within scope:** no recommendation of a deductible, model or insurer; no medical advice; no personal data.
3. **Understands the caller:** Swiss German dialects, French, Italian and English in; answer in the caller's language.
4. **Sovereign:** only Apertus and open-weights models at runtime, deployable on-premise or air-gapped.

## 2. Constraints and context (arc42 §2, §3)

Apertus v1.5 (8B or 70B) does the core AI task, with no other LLM, not even as a fallback. At runtime
only open-weights supporting models run; closed tools (ElevenLabs, coding assistants) were used only
during development. Configuration is through `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`; no confidential
CSS data and no real customer data are used.

**System boundary.** The customer talks to a chat widget (voice or text). The backend runs speech to
text, guardrails, retrieval, the calculator and the checks locally. The **only** network call at
runtime goes to the Apertus endpoint (CSCS, via the Keera Gateway in Switzerland). It carries the
transcribed question, the last five exchanges and the retrieved passages; detected personal data is
replaced first. Out of scope: choosing a deductible or insurer, medical or legal advice, access to the
caller's own bills or policy, login, and a spoken answer in dialect ([docs/scope.md](docs/scope.md)).

## 3. Solution strategy and building blocks (arc42 §4, §5)

**Let Apertus understand and phrase, and let code decide what must be right.** Rules that must hold
even when the model drifts (no recommendation, no medical advice, no personal data, no invented amount)
are enforced in deterministic code before and after the model.

| Building block | Responsibility | Source |
| --- | --- | --- |
| Chat widget `<css-voicebot>` | Voice or text in, streamed answer cards with source chips, cost bar, "Einfacher erklären", spoken answer with barge-in; Angular Web Component, one tag in myCSS (AD5) | `frontend/` |
| HTTP API | `/api/stt`, `/api/answer` (+ `/stream`, server-sent events), `/api/tts`, `/api/bill/answer`, `/health` | `src/api/` |
| Speech to text | Swiss German Whisper (mlx-whisper on Mac, faster-whisper elsewhere), amounts and personal-data flag (AD3) | `src/stt/` |
| Input pre-checks | Deterministic medical, personal-data, prompt-attack, recommendation and out-of-scope rules before any model call | `src/router/`, `src/injection.py` |
| Router | One Apertus 8B call with constrained output, confidence from first-token logprobs; low confidence becomes `clarify` (AD4, AD6) | `src/router/` |
| Retrieval | Curated public sources; hybrid BM25 + bge-m3 search, full context as fallback (AD11) | `src/retrieval/` |
| Calculator | All arithmetic: Franchise, 10 % Selbstbehalt, cap CHF 700 / 350, with steps and assumptions | `src/calculator.py` |
| Answer generation | Apertus 70B writes from the brief, sources and calculator result, in the caller's language | `src/answer.py` |
| Post-checks | Nineteen machine checks per draft (source, numbers, recommendation, medical, PII, language, output allowlist); one retry, then a safe template (AD20) | `src/guardrails.py`, `src/certainty.py` |
| Text to speech | Qwen3-TTS reads only the checked answer, numbers as words; off with `TTS_ENABLED=0` (AD12) | `src/tts/` |

## 4. Runtime: the four challenge scenarios (arc42 §6)

One turn ([docs/flow.md](docs/flow.md)): audio → Whisper → pre-checks → Apertus 8B router → retrieval +
calculator → Apertus 70B answer → post-checks → answer with sources, or a fixed template when the bot
is not sure → optionally read aloud.

- **Sourced answer about the sample bill** (cases 2, 9): the 8B extracts Franchise 300 and bill 1'000;
  `calculate()` returns 300 + 10 % × 700 = **CHF 370** for the insured and 630 for the insurer; the 70B
  explains it and cites `bag-kostenbeteiligung` and `css-kostenbeteiligung`. Check C-NUM rejects any
  amount not from the calculator, a cited source or the caller.
- **Recommendation request** (case 7): a deterministic rule and the router label `decline` lead to three
  neutral factors from BAG/Priminfo and a next step (BAG Franchise calculator, CSS advice). C-REC blocks
  any choice of deductible.
- **Ambiguous request** (cases 4, 8): the router or input rules return `clarify`; the bot asks exactly one
  targeted question, and the answer is used in the next turn (last five exchanges are sent).
- **Unanswerable or out of scope** (case 10): code, not the model, sets `handover`; the bot accepts no
  insurance number and names customer service and myCSS. Medical emergencies get the CSS medical line and 144.

Spoken answers stream sentence by sentence (first audio after about 0.3 s on a Mac); pressing the
microphone stops the audio and the server-side synthesis at once ([details B](docs/report-details.md#b-spoken-answer-and-barge-in-report-4-arc42-6)).

## 5. Deployment and target architecture (arc42 §7)

**Target: a) on-premise and b) air-gapped, and therefore also c) sovereign Swiss cloud.** The
application knows the model only as an OpenAI-compatible endpoint. On-premise, Apertus v1.5 is served
with vLLM (`ghcr.io/swiss-ai/vllm_apertus_1.5_release`) and only `LLM_BASE_URL` changes. Everything else
runs in one container: FastAPI backend, Whisper, Qwen3-TTS and bge-m3 weights baked in from pinned
Hugging Face revisions with `HF_HUB_OFFLINE=1`, calculator, knowledge base and widget. No CDN, no
external fonts, no telemetry, no cloud AI API ([details C](docs/report-details.md#c-build-time-and-runtime-dependencies-report-5-arc42-7)).

**Measured** ([arc42 §7.5](docs/architecture/07-deployment-view.md#75-scaling-plan-css-39)): one 4 vCPU
container transcribes about 5 questions per minute; the answer step handled 10 simultaneous callers with
0 errors (median 12.8 s). The server is stateless and scales out. CI builds and smoke-tests the image on
every pull request and publishes it to GHCR (AD7). The live demo runs on a Mac with MLX; in the container
TTS on CPU is slower than real time, so CPU hosts should set `TTS_ENABLED=0`.

## 6. Use of Apertus (arc42 §8.6, AD1, AD4, AD6)

Instruct models `swiss-ai/Apertus-v1.5-70B` and `swiss-ai/Apertus-v1.5-8B` (gateway names
`apertus-v1-5-70b`, `apertus-v1-5-8b`), inference only, no fine-tuning, quantisation or adapters on our side:

1. **Router (8B):** `structured_outputs` with a fixed `choice`, temperature 0, few-shot prompt, class probabilities from logprobs.
2. **Calculator inputs (8B):** extracts bill amount, Franchise and amounts already paid as JSON; Python computes.
3. **Answer (70B):** writes from a behaviour-specific brief, the sources and the calculator result; may return
   `not_covered` instead of guessing. Written Swiss German gets Swiss German answers (CSS-61, CSS-92).
4. **Eval only, fact check (70B or 8B):** checks each answer against its cited sources (AD9).

Choices were measured: 8B and 70B both reach 96.9 % on 64 held-out router examples, and the 8B is three
times faster (131 vs 405 ms median) ([docs/router-evaluation.md](docs/router-evaluation.md)).

## 7. Safety, uncertainty and privacy (arc42 §8.1 to §8.4)

Rules G1 to G15 and their checks: [docs/guardrails.md](docs/guardrails.md); threat model: [docs/security.md](docs/security.md).

- **No recommendation, no medical advice** (G1, G2): deterministic pre-checks, the same rules in the
  prompt, post-checks C-REC / C-MED. Recommendation requests still get neutral factors and a next step.
- **Grounding** (G3, G4): no retrieved source, no factual answer. C-SRC checks that every cited ID was
  retrieved; the UI shows title, link and retrieval date of each source.
- **Uncertainty** (G5, G13): "not sure" means no source, a low-confidence route, missing calculator inputs,
  two failed post-checks or `not_covered`. The bot then asks or says it has no reliable answer and names a
  channel; every calculation states its assumptions.
- **No personal data, nothing stored** (G6, AD10): detected data is replaced before Apertus; the chat lives
  in the browser; the server logs only route, check results, source IDs and latency.
- **Prompt injection:** a phrase list before the model and an output allowlist (C-ALLOW) after it,
  tested with 58 adversarial cases and a red-team run.

## 8. Models, data and licences (arc42 §8.6)

| Model | Version | Role | Licence | Runs |
| --- | --- | --- | --- | --- |
| Apertus v1.5 70B | `swiss-ai/Apertus-v1.5-70B` HF rev `b212ebf` (release of 3 Nov 2026), gateway `apertus-v1-5-70b` | **runtime:** answer; eval: fact check | Apache-2.0 + Apertus AUP | CSCS, Keera Gateway |
| Apertus v1.5 8B | `swiss-ai/Apertus-v1.5-8B` HF rev `1519de0` (3 Nov 2026), gateway `apertus-v1-5-8b` | **runtime:** router, calculator inputs, smalltalk; eval | Apache-2.0 + AUP | CSCS, Keera Gateway |
| Swiss German Whisper | `gcoli/whisper-large-v3-swiss-german-mit` rev `c27284d`; Mac: `-mlx-q8` (repo of 4 Dec 2026) | **runtime:** speech to text; dev: STT test CSS-9 | MIT | local |
| Qwen3-TTS 0.6B CustomVoice | `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` rev `85e237c`; Mac: `mlx-community/...-bf16` rev `6415d95` | **runtime:** reads the checked answer aloud | Apache-2.0 | local |
| bge-m3 | `BAAI/bge-m3` | **runtime:** search embeddings | MIT | local |
| ElevenLabs TTS | Eleven v4 | **dev only:** synthetic test audio | proprietary (paid plan) | ElevenLabs cloud |
| Claude via Claude Code (Anthropic) | Opus 5.5, Sonnet 5.5, Fable 5.2 | **dev only:** coding assistant for code, docs, tests | proprietary | Anthropic cloud |
| GPT (OpenAI) | GPT 6 Sol, GPT 6 Luna | **dev only:** coding assistant | proprietary | OpenAI cloud |

The gateway does not report which revision it serves; the HF revisions above are the v1.5 release we
target. No closed model is part of the running system; no personal data went to any development tool.

| Data | Origin | Licence / terms |
| --- | --- | --- |
| 10 test audios, expected behaviour, 2 synthetic bills (`data/`) | CSS challenge material | provided by CSS for the challenge; synthetic, no personal data |
| Knowledge base, 46 files (`src/knowledge/`) | BAG, Priminfo, KVG/KVV, CSS public pages, each with URL, date and hash | federal pages: free use with source; laws: not protected (URG Art. 5); CSS pages: public pages of the challenge partner, no written licence found, use accepted by the team on 5 Dec ([docs/legal-check.md](docs/legal-check.md)) |
| 141 synthetic text, 275 edge, 58 adversarial cases, 194 router examples | written by the team | Apache-2.0 with the repo |
| Synthetic audio (`data/synthetic_audio/`) | team scripts, ElevenLabs voices | generated under the team's paid ElevenLabs plan, which allows use and publication ([docs/legal-check.md](docs/legal-check.md)) |

## 9. Key decisions and evaluation (arc42 §9, §10)

Decisions AD1 to AD25 are in [arc42 §9](docs/architecture/09-architecture-decisions.md). The defining
ones: 70B answers, 8B routes (AD1, AD6); a deterministic flow around one router call (AD4); Swiss German
Whisper (AD3); nothing stored on the server (AD10); open-weights Qwen3-TTS in Standard German, French,
Italian and English, since the only open Swiss German voice is non-commercial (AD12).

The 10 CSS cases are the ground truth and a gate (`src.testset_router` fails if one breaks). We score
with CSS's criteria V1 to V6 plus correctness and calculation ([docs/eval.md](docs/eval.md)).
Full results: [details D](docs/report-details.md#d-evaluation-results-in-full-report-9-arc42-10).

| What | Result |
| --- | --- |
| End to end, T1 to T10 (text / from audio) | **10/10** right behaviour and all checks / **15/15** incl. 5 synthetic audios, WER 0.04 |
| End to end, 141 synthetic text cases | **128/141** all checks (quality run 4) |
| Guardrails, T1 to T10 + A1 to A53 | **62/63** pass |
| Edge cases, 275 synthetic | **78 %** after manual reading, behaviour right 85 % |
| Spoken answers, TTS → STT round trip, 21 answers | every amount heard back in 20/21; first audio 0.33 s median |
| Latency, full answer turn | median 10.2 s, p95 18.9 s, dominated by the 70B on the shared gateway |

## 10. Limitations (arc42 §11)

The main ones: the shared gateway (about 150 teams) made answers take 4 to 92 s; Whisper writes Standard
German, so spoken dialect is not kept and there is no per-dialect error rate; the test voices are
synthetic; keyword rules can miss new phrasings; hospital contribution and insurer-specific models are
explained but not calculated. Not tested: real callers, noise, more than 10 users, a GPU host. Full list:
[details E](docs/report-details.md#e-limitations-report-10-arc42-11) and [arc42 §11](docs/architecture/11-risks-and-technical-debt.md).

## 11. Reproducibility

Developed on Apple Silicon Macs (M2 Pro, M4); load test in Docker on `linux/amd64`, 4 vCPU. Python 3.12
with `uv` (locked in `uv.lock`). Router and calculator calls run at temperature 0; answer wording varies,
checks and amounts are deterministic. Copy `.env.example` to `.env`, set `LLM_NAME`, `LLM_BASE_URL`,
`LLM_API_KEY` ([docs/setup-inference.md](docs/setup-inference.md)), then:

```bash
uv sync && uv run pytest                         # unit tests, no model calls
uv run python -m src.testset_router              # CSS gate: the 10 cases
uv run python -m src.answer_eval                 # end to end, T1-T10 + 141 cases
uv run python -m src.start                       # builds what is missing, app at http://localhost:8000
docker compose up --build                        # same app as one container
```

Exact commit: [`e37d7b8`](https://github.com/arber1108/CSS-Hack-Apertus-Challenge/commit/e37d7b8ba417b045f1e06de779d02caf6bf09699). Report licence: CC-BY-4.0; code: Apache-2.0 (`LICENSE`).

## References

- Challenge: [challenge_description.md](challenge_description.md); arc42: [docs/architecture/](docs/architecture/README.md); details: [docs/report-details.md](docs/report-details.md); eval log: [docs/eval.md](docs/eval.md)
- Apertus v1.5: <https://huggingface.co/swiss-ai/Apertus-v1.5-70B>, <https://huggingface.co/swiss-ai/Apertus-v1.5-8B>
- Swiss German Whisper: <https://huggingface.co/gcoli/whisper-large-v3-swiss-german-mit>
- Qwen3-TTS: <https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice>; bge-m3: <https://huggingface.co/BAAI/bge-m3>
- arc42 template, Hruschka and Starke, CC BY-SA 4.0: <https://arc42.org>
- BAG and Priminfo sources: listed with URL and date in `src/knowledge/`
