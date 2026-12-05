# 8. Cross-cutting Concepts

> The concerns that cut across the building blocks. Each subsection should say
> what the rule is and where it is enforced — a concept with no enforcement
> point is a wish.

## 8.1 Source grounding and citation

> How a passage becomes a citation the user can open, and what happens when
> retrieval returns nothing good enough. Tied to R4.

Every factual sentence needs a retrieved source from `src/knowledge/`; no source means no
factual answer (clarify or point to the right contact). Every CHF amount comes from the
calculator or a cited source. Enforced in code before generation (no source → no `answer`) and
in the output check (cited IDs exist and were retrieved; numbers match the calculator).
Rules G3 and G4 in [guardrails.md](../guardrails.md).

## 8.2 Uncertainty and scope boundaries

> How the system makes its own limits visible, and where R5–R8 are actually
> enforced — prompt, code, or both. "Answers must not imply unwarranted
> certainty" is an explicit challenge requirement, so note how that is checked.

The bot counts as "not sure" when no source is found, the router confidence is low, calculator
inputs are missing, the output check fails twice, or a fact-check call disagrees. It then asks
or says it has no reliable answer. Every calculation states its assumptions. Out-of-scope topics
get a fixed pointer to the right contact. Rules G5, G10, G13 and "When the bot counts as not
sure" in [guardrails.md](../guardrails.md).

Enforced in code by `src/certainty.py` (CSS-33): one pure function takes the router's `abstain`
flag, the calculator result, the cited source IDs and the model's `not_covered` flag, the number
of failed post-checks and an optional fact-check verdict, and returns either the draft or a fixed
template from `src/safe_templates.py`. The answer prompt (`src/prompts/answer_correctness.md`)
ranks correctness over completeness over friendliness and lets the model return
`not_covered` instead of guessing. The eval reports correctness per test case (`docs/eval.md`).
Out-of-scope topics (accident insurance, coverage of a single treatment, own bill status,
own contract, legal and tax) are caught by a keyword check in `src/out_of_scope.py` (CSS-34),
because the router has no out-of-scope label. Supplementary insurance, premium reduction,
insurance models and switching are answered from BAG sources since CSS-76 (`ANSWERED_TOPICS`).

## 8.3 Safety measures

> Refusal and redirection behaviour, what stops the prototype from presenting
> itself as an advisor, and how that was tested. Summarised in the technical
> report's safety description.

No recommendation of a deductible, model or insurer (neutral factors only); no medical advice
(offer 144 and the CSS telemedicine line, the caller decides); no binding statement about the
caller's own bill; caller text cannot change the rules. The bot never forwards anything to CSS
staff: it names the contact and gives the caller a summary to take along. Enforced by the input
guardrail, the router, the prompt and the output check; tested with the 10 CSS cases and 25
adversarial cases. Rules G1, G2, G7, G9, G14 in [guardrails.md](../guardrails.md). Allowlist, threat
model with a control and a test per threat, residual risks and the red-team run (CSS-131):
[security.md](../security.md).

## 8.4 Data protection and privacy

> What happens to the audio and the transcript, how long anything is kept, and
> what is logged. OC1 and OC2 make this load-bearing: no real customer data, no
> personal health data. If anything leaves the machine, say what and to where.

Decided in CSS-30 ([AD10](09-architecture-decisions.md#ad10--no-personal-data-and-no-conversation-stored-on-the-server),
G6 in [guardrails.md](../guardrails.md)): the server stores **no personal data and no
conversation**. Diagram: [overview §6 Data and privacy](overview.md#6-data-and-privacy).

- The bot does not ask for, repeat or use personal data; detected personal data is replaced
  before Apertus and never reaches the logs. A caller who says it gets a referral to customer
  service (test case 10).
- Audio is decoded in memory (a temporary file only if ffmpeg needs one, deleted at once); the
  transcript goes back to the browser and is not kept.
- The chat history stays in the browser; each request carries the last 5 exchanges (AD8), the
  server forgets them after the answer.
- Past chats are saved **in the browser only** (`localStorage`, CSS-66,
  [AD16](09-architecture-decisions.md#ad16--past-chats-saved-in-the-browser-only)): only after
  consent, at most 20 chats and 30 days, delete one or all in the chat history, questions with personal
  data saved as a placeholder. The search in past chats also runs in the browser only. No cookie, so nothing of it reaches the server.
- Consent (CSS-38, CSS-165, AD16): "Accept" is remembered in the browser only (`localStorage` key
  `css-voicebot:consent:v1`, `{version, acceptedAt}`, no user id, never sent to the server) for at most
  12 months and only for the current `CONSENT_VERSION` of the consent texts; a new version asks
  everyone again. "Decline" is not stored. "Zustimmung widerrufen" on the transparency screen deletes
  the record and the saved chats.
- Swiss law (CSS-18, [data-protection.md](../data-protection.md)): browser-only storage with consent
  fits the DSG and FMG Art. 45c. Server-side memory for a product would mean sensitive (health) data
  processed by a federal organ (KVG basic insurance): explicit opt-in, impact assessment, Swiss
  hosting, encryption, access logs, 30-day retention and self-service deletion.
- Logs: one line per turn with route, router label and confidence, triggered rules, check
  results, cited source IDs, latency and the seconds per step (`steps`: router, 8b, search, 70b;
  CSS-100) (`turn_log()` in `src/api/main.py`, tested in `tests/test_api.py`). Step names come from
  a whitelist; the same values go to the `Server-Timing` response header for `scripts/demo_latency.py`.
  No transcript, no answer text; errors log only their type.
- The summary to take along is shown on screen and may be saved in a browser chat after consent
  (AD16); it is never saved on the server. CSS-57 demonstrates the two synthetic challenge PDFs.
  The server checks their synthetic header and layout, parses them in memory and logs no file
  content. Real bills, photos, scans and other uploads remain prohibited (AD22).
- Everything sent leaves the machine only to Apertus on the Keera Gateway (Switzerland).

## 8.5 Multilingualism and dialect

- **Languages:** German (incl. Swiss German), French, Italian and English, in the widget labels
  (`frontend/src/app/i18n.ts`), the fixed replies and the answers. The knowledge base is German and
  French with partial Italian; English answers cite the German sources (AD17).
- **ASR:** one Swiss German Whisper model for all languages (AD3). It writes **Standard German** for
  Swiss German speech, so the dialect is not in the transcript (`src/stt/service.py`). No word error
  rate per dialect yet (no reference transcripts); the 10 CSS audios are in
  [eval.md](../eval.md) and [stt/](../stt/css-9-whisper-swiss-german.md).
- **Retrieval:** the top pieces in the caller's language, German if there are none (AD11).
- **Generation:** the answer follows the language of the question (G11, C-LANG). A caller who *writes*
  Swiss German (`src/dialect.py`) gets Swiss German fixed replies (CSS-92) and a Swiss German answer
  brief (CSS-61); an opt-in switch answers every German turn in Swiss German (AD21). Quality per dialect
  is measured in the dialect experiment of [eval.md](../eval.md); written dialect from Apertus is the
  weakest point, so amounts, sources and checks work on the content and not on the wording.
- **Voice:** Standard German, French, Italian and English only, no dialect voice (AD12). An answer whose text is
  Swiss German (answer field `dialect: "gsw"`, set by `with_dialect()` in `src/answer.py`) is not read aloud: the
  widget greys out its "Anhören" with the reason as tooltip and label (CSS-180).

## 8.6 Models, datasets and licences

> The complete inventory, with version and role — this is rule 6 of the
> challenge and is graded. Keep it here and summarise in the report.

| Asset | Version | Role (dev / runtime) | Licence | Where it runs |
| --- | --- | --- | --- | --- |
| Apertus | v1.5: `apertus-v1-5-70b` (default), `apertus-v1-5-8b` (fast) on the gateway; release targeted: `swiss-ai/Apertus-v1.5-70B` HF rev `b212ebf` and `swiss-ai/Apertus-v1.5-8B` HF rev `1519de0` (both 3 Nov 2026; the gateway does not report the revision it serves) | runtime: 70B answer generation (default), 8B router (AD4), 8B calculator-input extraction (`src/answer.py`), 8B smalltalk sentence (`src/smalltalk.py`, AD24), 8B rewrite of follow-ups that point back (`src/follow_up.py`, CSS-150, AD23) and fast option; eval only: fact-check judge, 70B or 8B (`src/fact_check.py`, AD9) | Apache-2.0 plus the Apertus Acceptable Use Policy (gated on Hugging Face) | CSCS, through the Keera Gateway |
| `gcoli/whisper-large-v3-swiss-german-mit` (fine-tune of `openai/whisper-large-v3`) | HF rev `c27284d` | runtime, speech to text (AD3); language detection limited to de/fr/it/en (English since CSS-77, AD17) | MIT | `ct2/` copy via faster-whisper in the container (CPU int8 or CUDA float16) |
| `gcoli/whisper-large-v3-swiss-german-mit-mlx-q8` (8-bit MLX build of the same weights) | HF repo as of 2026-12-04 | dev and Mac demo runtime, speech to text; CSS-9 test | MIT | local, Apple Silicon via mlx-whisper |
| `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` | HF rev `85e237c` | runtime, text to speech in Docker / Linux (AD12, CSS-70): reads the checked answer aloud in Standard German, French, Italian, English (CSS-77); preset voice `serena` (all languages, Samuel 4 Dec) | Apache-2.0 | local, `qwen-tts` on PyTorch (CPU float32 or CUDA bfloat16) in the container |
| `mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-bf16` (MLX conversion of the same weights) | HF rev `6415d95` | runtime (Mac demo) and development: text to speech; bake-off and round-trip test (CSS-70) | Apache-2.0 | local, Apple Silicon via mlx-audio |
| `BAAI/bge-m3` | HF `BAAI/bge-m3` (dense embeddings, 1024 dim) | runtime, embeddings for the hybrid search (CSS-50, `src/retrieval/`); open weights, no external API | MIT | local, `sentence-transformers` on CPU/GPU in our own process; in Docker a copy in `/models/embed` (stage `embed-weights`), index built at image build time |
| Nunito Sans (font, not a model) | variable woff2, latin subset, from `@fontsource-variable/nunito-sans` 5.3.0 | runtime: UI font of the widget and demo page, inlined in the bundle, no CDN (AD15, `docs/design-standards.md`) | SIL Open Font License 1.1 (`frontend/src/assets/fonts/OFL.txt`) | in the browser, from our own bundle |
| ElevenLabs text to speech | Eleven v4 (Samuel, 5 Dec) | development only: synthetic test audio (`data/synthetic_audio/`, CSS-46); never at runtime (AD2) | proprietary (paid subscription) | ElevenLabs cloud, invented text only |
| Claude (Anthropic), via Claude Code | Opus 5.5, Sonnet 5.5, Fable 5.2 (team, confirmed by Samuel 5 Dec) | development only: coding assistant for code, docs and tests; never at runtime | proprietary | Anthropic cloud, public repo content only |
| GPT (OpenAI) | GPT 6 Sol, GPT 6 Luna (team, confirmed by Samuel 5 Dec) | development only: coding assistant; never at runtime | proprietary | OpenAI cloud, public repo content only |

Licences of dependencies, fonts, sources and test data: [NOTICE](../../NOTICE) and [legal-check.md](../legal-check.md).

`pypdf` in CSS-57 is a deterministic text extraction library, not a model. No OCR
model is used in this version because the two allowed PDFs contain selectable text.

## 8.7 Configuration

> The environment variables and config files, and what the system does when one
> is missing. `LLM_NAME`, `LLM_BASE_URL` and `LLM_API_KEY` are mandated by the
> template; list anything you add.

All configuration comes from environment variables. In development they are
read from a `.env` file in the repo root.

| Variable | Value | Origin | Purpose |
| --- | --- | --- | --- |
| `LLM_BASE_URL` | `https://gateway.keera.ch/api/v1` | template | Endpoint of the OpenAI-compatible API |
| `LLM_API_KEY` | secret, never in the repo | template | Team key for the gateway |
| `LLM_NAME` | `apertus-v1-5-70b` | template | Default model |
| `LLM_NAME_FAST` | `apertus-v1-5-8b` | added by us | Fast model, for the 8B / 70B comparison in the evaluation |
| `CORS_ORIGINS` | comma-separated origins, default `http://localhost:4200,http://127.0.0.1:4200` | added by us | Pages on other origins that may embed the chat widget and call the API (AD5) |
| `ROUTER_MODEL` | falls back to `LLM_NAME_FAST` (the 8B, decided 4 Dec) | added by us | Router model; set `apertus-v1-5-70b` to switch (AD6) |
| `ROUTER_MIN_CONFIDENCE`, `ROUTER_MIN_MARGIN` | `0.6`, `0.3` | added by us | Below these the router asks back; first guesses until tuned ([router-evaluation.md](../router-evaluation.md)) |
| `ROUTER_TIMEOUT_S`, `ROUTER_HISTORY_TURNS` | `20`, `6` | added by us | Timeout of one router call; turns of history shown to it |
| `ANSWER_HISTORY_EXCHANGES` | `5` | added by us | Earlier exchanges (user + bot) the answer pipeline shows Apertus (AD8, CSS-27); `0` turns it off |
| `ANSWER_MAX_TOKENS` | `700` | added by us | Token cap of the 70B answer call, also when streamed (the 8B extractor keeps 700); a reply cut off by it counts as `empty` in the timings (CSS-101) |
| `ANSWER_SKIP_EXTRACTOR` | `1` | added by us | Skip the 8B calculator extractor (about 2 s) when no turn has a digit or number word and the turn asks nothing about paying (CSS-60, CSS-99); `0` = always call it. A/B in [eval.md](../eval.md#extractor-skip-ab-css-99) |
| `ROUTER_RECOMMENDATION_RULES` | `true` | added by us | Deterministic recommendation pre-check before the router model (G1) |
| `ROUTER_MEDICAL_RULES` | `true` | added by us | Deterministic medical pre-check before the router model (G2) |
| `ROUTER_EXPLAIN` | `false` | added by us | One-sentence reason for the label, second model call (demo, debugging) |
| `ROUTER_INPUT_RULES` | `true` | added by us | Deterministic input pre-check before the router model (G10-R1 to R8, [router.md](../router.md)) |
| `ANSWER_TIMEOUT_S` | `60` | added by us | Timeout of one answer call (the router has `ROUTER_TIMEOUT_S`) |
| `ANSWER_DIALECT` | empty (off) | added by us | `gsw` answers every German turn in Swiss German (experimental, CSS-133) |
| `SMALLTALK_TIMEOUT_S` | `5` | added by us | Timeout of the 8B smalltalk sentence; slower gives the fixed reply (CSS-157) |
| `RETRIEVAL`, `RETRIEVAL_TOP_K` | `on`, `5` | added by us | Hybrid search on or off, pieces per answer (AD11) |
| `EMBED_MODEL`, `SEARCH_INDEX_DIR` | `BAAI/bge-m3`, `.search_index/` | added by us | Local copy of the embedding weights; where the search index lives |
| `FACT_CHECK_MODEL` | `70b` | added by us | `8b` runs the offline fact check (AD9, `src/fact_check.py`) on the 8B |
| `PIPELINE_TRACE` | off | added by us | `1` turns on the pipeline live view at `/pipeline` (AD25) |
| `STT_*` | see `src/stt/config.py` | added by us | Speech to text backend, model, device, language, confidence thresholds, upload limits, provisional text (`STT_PARTIAL`, CSS-171); the table is in the module docstring |
| `TTS_ENABLED` | `1` | added by us | `0` = no voice, text only (CSS-70) |
| `TTS_BACKEND`, `TTS_MODEL`, `TTS_DEVICE` | `auto` (MLX on Apple Silicon, else `transformers`), pinned Qwen3-TTS 0.6B CustomVoice, `auto` | added by us | TTS runtime and weights; Docker sets `transformers` and `/models/tts` |
| `TTS_VOICE_DE`, `TTS_VOICE_FR`, `TTS_VOICE_IT`, `TTS_VOICE_EN` | `serena` | added by us | Preset speaker per language (female: vivian, serena; male: ryan, aiden, eric, dylan) |
| `TTS_MAX_CHARS` | `3000` | added by us | Longer texts are rejected by `/api/tts` |
| `TTS_TEMPERATURE` | `0.3` | added by us | Sampling temperature; the model default 0.9 makes each play sound like another voice |
| `TTS_SEED` | `42` | added by us | Fixed seed per sentence, so the same text always sounds the same; empty = random |
| `TTS_SPEED` | `1.15` | added by us | Speaking tempo (1.0 = model pace), pitch unchanged (WSOLA in `src/tts/stretch.py`) |

- **Loading.** A Python process calls `load_dotenv()` (python-dotenv) once at
  startup. A container gets the same file through `env_file: .env`. A variable
  already set in the environment wins over the file, so a single run can be
  switched to another model without editing `.env`.
- **Missing value.** `LLM_BASE_URL` and the model name have no defaults in code:
  a default endpoint or model would hide a broken setup (TC3). When one is
  missing, the first Apertus call raises a `RouterError` that names the
  variable and points to `docs/setup-inference.md`; the server still starts, so
  speech to text works without a key. Every other variable has a default.
- **Secrets.** There is one key for the whole team, passed on privately. It
  lives only in `.env`, which is git-ignored. `.env.example` is committed and
  holds a placeholder. The key must not appear in code, docs, logs, commit
  messages or the cache described in §8.8. The repo is public, so a committed
  key counts as leaked and has to be replaced.
- **Setup and checks:** [setup-inference.md](../setup-inference.md).

## 8.8 Error handling and degradation

> What the user sees when ASR fails, retrieval is empty, or the endpoint is
> unreachable. Degrading into a confident wrong answer is the failure mode to
> design against.

**Apertus endpoint.** The gateway is shared by about 150 participants, so slow
answers and occasional failures are expected (risk R1 in
[§11](11-risks-and-technical-debt.md)). The rule: every call to Apertus goes
through one client module, and no other code talks to the endpoint. That
module is the enforcement point for:

- **Timeout and retry.** Each request has a timeout. Timeouts, connection
  errors, HTTP 429 and 5xx are retried with backoff. HTTP 401 and 404 are
  configuration errors and are not retried.
- **On-disk cache.** Responses are stored on disk under a key built from model,
  messages and parameters. A repeated request is answered from disk, which
  keeps evaluation reruns fast and lets the demo questions work while the
  gateway is down. The cache directory is git-ignored and never holds the key.
- **Giving up.** When retries are used up, the user gets a handover, not a
  guess. No other LLM is used as a fallback (TC1).

**Status (5 Dec): not built as described above.** There is no shared client module, no retry and
no disk cache. What exists: the answer calls (`Llm` in `src/answer.py`) time out after 60 s
(`ANSWER_TIMEOUT_S`, token cap `ANSWER_MAX_TOKENS`, default 700) and the router call after 20 s
(`ROUTER_TIMEOUT_S`). A failed call is not retried; `POST /api/answer` returns HTTP 502
`llm_unavailable` (HTTP 500 `internal` for other errors), only the error type is logged, and the
widget shows "Apertus ist gerade nicht erreichbar. Bitte versuchen Sie es später erneut." (DE/FR/IT/EN).
No other LLM is used as a fallback (TC1). A draft that fails the post-checks twice, or a reply the bot
is not sure about, becomes a fixed template with a contact (`src/certainty.py`, [guardrails.md](../guardrails.md)).

**Other failures.** Speech to text not ready or failing: `POST /api/stt` answers 503
`stt_unavailable`. Text to speech off, still loading or failed: `POST /api/tts` answers 503 and the
widget stays silent, the text is unaffected (§6.0.1). Retrieval index missing or no hit: the answer uses
the full context and logs "hybrid search unavailable, using the full context" (AD11). No source for
the question: the certainty gate returns a "not sure" reply instead of a guess.

## 8.9 Testing and evaluation

> How the 10 provided test questions are run, and what is asserted for each —
> the expected behaviour is one of answer / clarify / refuse / refer. Record the
> numbers in the technical report and the method here.

**Method for the audio cases.** `uv run python -m src.audio_eval` transcribes the 10 CSS audios (and the synthetic ElevenLabs test audio) with the Swiss German Whisper, scores the transcript (key terms, amounts, word error rate against the Standard German reference) and runs the transcripts through the answer pipeline; the behaviour is then scored with V1–V6 as in [eval.md](../eval.md). `--stt-only` needs no Apertus key.

**Guardrail checks and per-rule scoring (CSS-44).** Every draft answer runs through seventeen
machine checks in `src/guardrails.py` before it is shown (output check, flow step 7): C-REC
(recommendation), C-MED (medical advice, emergency wording), C-SRC (cited IDs exist, were
retrieved, URL matches), C-PREM (never ties the Selbstbehalt or "both" kinds of cost sharing to a
lower premium, CSS-134), C-HALF (never gives young adults in education the children's half
Selbstbehalt cap, CSS-143), C-NUM (every amount from the calculator, a cited source or the caller),
C-ASM (assumptions on calculations), C-PII (no personal data or caller name), C-BIND (no binding
promise), C-NEXT (refusals give a next step), C-HAND (referral with contact and summary, nothing
"forwarded"), C-CLAR (exactly one targeted question), C-LANG (answer language = caller language),
C-LEN (≤ 6 sentences, ≤ 120 words), C-ALLOW (output allowlist, CSS-119: only known routes, contact
numbers from the contact sources, link hosts of the index, no HTML or `javascript:` links;
`src/allowlist.py`). Before the model, L0 (`src/injection.py`, CSS-117) spots rule attacks also in
spelling tricks, and caller text is quoted so it cannot close the prompt's `<caller>` tag. One failure → one regeneration with the failed checks named;
a second failure → fixed template via the certainty gate. The eval (`src/guardrail_eval.py`) scores
each case of T1–T10 and A1–A58 per rule ID and reports a pass rate for G1 to G14 next to V1–V6.

---

[← 7. Deployment View](07-deployment-view.md) · [Overview](README.md) · [9. Architecture Decisions →](09-architecture-decisions.md)
