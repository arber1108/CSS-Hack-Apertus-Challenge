# 9. Architecture Decisions

> The decisions worth a record are the ones that were genuinely contested, hard
> to reverse, or surprising to a newcomer. One row each; add the full reasoning
> underneath for the ones that need it.

| # | Decision | Status | Date | Consequences |
| --- | --- | --- | --- | --- |
| AD1 | Apertus v1.5 70B is the default model, 8B the fast option; no thinking variants | accepted | 2026-12-04 | Slower answers than 8B alone; both models are run in the evaluation |
| AD2 | The answer is text, in the caller's dialect; speech output only as an extra with a self-hosted open-weights TTS, never ElevenLabs | accepted | 2026-12-04 | No voice reply in the minimum scope; dialect quality must be measured per dialect |
| AD3 | Speech to text with `gcoli/whisper-large-v3-swiss-german-mit`, faster-whisper in the container, MLX on Mac | accepted | `2026-12-04` | Same weights everywhere; number words need parsing; gsw and de not told apart |
| AD4 | Input flow: one deterministic guardrail (medical emergency), Apertus 8B once as router, no source means an honest "no reliable answer", numbers only from the calculator, deterministic output check with one regeneration; handover to people only in medical emergencies | accepted | 2026-12-04 | Fast and testable, only Apertus at runtime; personal data a caller says is not used, repeated or stored (G6, AD10) and leads to a referral to customer service (test case 10) |
| AD5 | Chat UI as an Angular Elements Web Component `<css-voicebot>`, talking to the backend through one swappable `ChatBackend` | accepted | 2026-12-04 | Embeds in myCSS (Angular / Ionic) and any page with one tag; Node needed to build; Angular runtime shipped inside the bundle |
| AD6 | The router is a self-contained module (`src/router/`) with one interface `route(text, history)`, an optional HTTP endpoint (planned for a Java backend; the backend became Python, which calls `route()` directly), config by environment variables, and the router model as a config switch; **router model: Apertus 8B** (decided 4 Dec, 70B one switch away), deterministic medical and recommendation pre-checks before the model | accepted | 2026-12-04 | Easy to mount into the main app (two lines) or run alone; thresholds are first guesses until tuned (CSS-21); the rule lists need extending with real wordings |
| AD7 | CI/CD: GitHub Actions, one environment (`main`), one Docker image in GHCR, no Kubernetes, no deploy target | accepted | 2026-12-04 | Every push is tested and every commit on `main` gives a pullable image; nothing is hosted, the demo runs on a Mac |
| AD8 | Conversation context (CSS-27): the widget keeps the chat in the browser and sends the **last 5 exchanges** with each question; the answer pipeline puts them into the answer prompt and the calculator-input prompt as context; the server stores nothing (CSS-30) | accepted | 2026-12-04 | Follow-up questions work ("und mindestens?"). Measured: the history adds ~3.4k characters to a ~43k-character answer prompt (~8 %, at most 6k with turns cut at 600 characters). Earlier bot answers are not sources; amounts count only if the caller said them; caller turns with personal data are replaced before the model call. A summary instead of raw turns is left for later |
| AD9 | Fact check (CSS-35): a second Apertus call checks each generated answer against its cited sources, **only in the eval, not live** (Piri, 4 Dec); `src/fact_check.py` wraps the pipeline and applies the verdict like the live certainty gate would | accepted | 2026-12-04 | Demo latency unchanged. Measured: 70B judge +1.6 s mean, 0 flagged; 8B judge +0.4 s, 2 false positives; recommendation: keep it eval only (70B if ever live) |
| AD10 | Data storage (CSS-30): the server stores **no personal data and no conversation**. The chat lives only in the browser; logs keep route, check results and latency per turn, nothing the caller said | accepted | 2026-12-04 | Nothing to secure, retain or delete on the server; no transcripts for debugging or quality review of real calls; eval runs use the test sets instead |
| AD11 | Retrieval by default (CSS-51/53): a hybrid search (BM25 + bge-m3, `src/retrieval/`) passes the top 5 pieces plus the always-sources and the main page of the caller's language into the answer prompt; `RETRIEVAL=off`, a missing index or no hit falls back to the full context | accepted | 2026-12-04 | A/B after the new BAG pages: text set 71/80 instead of 63/80, T1–T10 10/10 both, 70B prompt 22k instead of 81k characters, 70B median 5.4 s instead of 7.2 s (`docs/eval.md`); bge-m3 loads at server start; needs the `search` group (a default uv group since 5 Dec, so `uv sync` installs it; `src.start` builds the index) and a built index, else it silently uses the full context |
| AD12 | Spoken answers with Qwen3-TTS 0.6B CustomVoice (open weights, Apache-2.0, self-hosted): MLX on the Mac, PyTorch in Docker; Standard German, French and Italian only, **no dialect voice** (Samuel, 4 Dec); numbers to words before TTS; the voice is an add-on behind `TTS_ENABLED` (CSS-70); an answer whose text is Swiss German is not read aloud, its "Anhören" is greyed out (answer field `dialect: "gsw"`, CSS-180) | accepted | 2026-12-04 | First audio after ~0.3 s on the Mac, about 2x faster than real time; all amounts in the 21 test answers survive TTS -> STT (§10); Docker image grows by the weights and PyTorch; CPU-only TTS is slow |
| AD13 | Caller mood (CSS-65, Piri 4 Dec): a Python pre-check (`src/emotion.py`) reads the turn and the caller's earlier turns as `neutral`, `confused`, `frustrated` or `distressed`; the reaction is a fixed sentence from `src/safe_templates.py` plus a shorter or simpler brief, never a live handover | accepted | 2026-12-04 | 0 ms, no model, testable offline; misses subtle tone and irony; the state is never logged (AD10) |
| AD14 | Context bar (CSS-71): the widget lets the caller pick adult/child, the Franchise (fixed steps) and the amount already paid this year; it is sent as `profile` with each question and kept in browser memory only. The pipeline reads it like the caller's own words (router input rules, calculator inputs, answer prompt); what the caller says in the current turn wins, and the widget fills the bar from what the caller says. The Selbstbehalt is not selectable (fixed by law) | accepted | 2026-12-04 | Saves the clarifying question for the Franchise (G10-R4) and makes multi-turn calculations stable. Not stored or logged (AD10); `turn_log` stays a whitelist |
| AD15 | UI design standards (CSS-72): one token set (`--vb-*`) in the style of the public css.ch look; font **Nunito Sans** (OFL 1.1) inlined in the widget bundle instead of CSS's Museo Sans, whose licence does not allow bundling | accepted | 2026-12-04 | One consistent look that agents can follow from `docs/design-standards.md`; no CDN or font request at runtime; bundle +41 kB; the look is close to CSS but not identical |
| AD16 | Saved chats (CSS-66): past chats are kept **in the user's browser only** (`localStorage`, key `css-voicebot:chats:v1`), after consent, at most 20 chats and 30 days, with delete one / delete all; questions flagged as personal data are saved as a placeholder; since CSS-165 also "Accept" of the consent banner (`css-voicebot:consent:v1`, versioned, 12 months, withdraw on the transparency screen; since CSS-188 also as the first-party cookie `css_voicebot_consent`, version and time only). **Partly supersedes AD10** (chat memory no longer gone when the page closes); the server side of AD10 is unchanged | accepted | 2026-12-04 | Users can reopen and continue a chat; nothing new reaches the server except the consent cookie (version and time, ignored, not logged; no endpoint, logs unchanged); the chat sits in plain text on the device, so it is readable by anyone using that browser profile until deleted |
| AD17 | English (CSS-77, Samuel, 5 Dec): a caller who writes or speaks English gets the **whole answer in English** (text, fixed replies, widget labels, voice) instead of the standard German fallback of G11. No new model: Apertus, Whisper large-v3 and Qwen3-TTS all know English. The knowledge base stays DE/FR/IT; English answers cite the German sources. **Supersedes** the English fallback of G11 (4 Dec) | accepted | 2026-12-05 | English callers are served in their language; all keyword checks (medical, recommendation, personal data, out of scope, amounts like `CHF 2,500`) needed English words; English STT accuracy of the Swiss German fine-tune is not measured yet (§11 R9) |
| AD18 | Charts (CSS-82, Arber): the answer JSON carries a `chart` field chosen by `src/chart.py` from the route (`split` for a calculation, `curve` for a Franchise / Selbstbehalt explanation); the numbers come from the calculator or the law parameters, the widget draws them; Apertus never writes chart data | accepted | 2026-12-05 | No new model, no extra latency; one Franchise only, so the chart never invites a comparison (G1); interactive bar with the Spitalbeitrag (CSS-87); year bar, age-group curves and maternity timeline on the same routes (CSS-87) |
| AD19 | "Einfacher erklären" (CSS-81): a **style flag** `style: "simple"` on `POST /api/answer`, not a changed question. The same question runs through the whole pipeline again (router, calculator, search, all checks); only the answer call gets a fixed plain-language brief. Only fixed values are accepted | accepted | 2026-12-05 | Same guardrails and sources as every answer, no free text from the client in the prompt; one more full answer call per tap (latency like a normal answer), the facts can in theory differ from the first answer, so the checks run again |
| AD20 | Streaming (CSS-62): the first 70B draft is streamed **sentence by sentence through the sentence-local checks**; the fully checked final answer always replaces the streamed text; fixed replies are not streamed | accepted | 2026-12-05 | First words before the 70B is done; a failed full check (C-SRC, C-LEN, C-ASM) never stays on screen, but may replace text the caller already read |
| AD21 | Experiment (CSS-133, Piri): an opt-in Swiss German answer mode, `ANSWER_DIALECT=gsw` or the request field `dialect: "gsw"`; it sets the same dialect flag as a caller who writes Swiss German (CSS-92/94), so every check runs unchanged; off by default, French/Italian/English untouched; no Swiss German voice, so a Swiss German answer (`dialect: "gsw"`) gets a greyed-out "Anhören" (CSS-180, AD12) | experimental | 2026-12-05 | Off = identical prompt and answer (test); widget switch "Mundart (experimentell)" on the info page, always shown there (Samuel, 5 Dec; no more `?dialect=1`), off by default and not stored |
| AD22 | CSS-57 demonstrates the two synthetic sample PDFs; synthetic header and layout check in the API, in-memory text extraction, calculator reconciliation, numeric-only Apertus context | accepted for demo | 2026-12-04 | Demonstrates upload without changing the prohibition on real personal bills; scans and other layouts require a later privacy and product decision |
| AD23 | Follow-ups that point back (CSS-150, Alperen, 5 Dec): when a turn has a reference word ("das", "dafür", "ça", "questo", "that", or starts with "Und ...") and an earlier caller turn exists, Apertus 8B rewrites it into one standalone question (`src/follow_up.py`). The router and the search read the rewrite; the answer call gets it as a hint next to the caller's own words and the history; every check still runs on the caller's words. A rewrite with a number from no caller turn, personal data or an injection is dropped. Not logged, not returned (AD10) | accepted | 2026-12-05 | One extra 8B call (about 0.5 to 1 s) on such turns only; fixes "Wie alt muss ich für das sein?" ending in the "nicht sicher verstanden" fallback (router abstain); the rewrite can still be wrong, then the answer has the original words and the history to fall back on |
| AD24 | CSS-156/157 (Arber): fifth router label `smalltalk`; one short Apertus 8B sentence plus a fixed hint, guarded in code (no number, amount, topic, medical or technical word, short, right language, else fixed text); no search, 70B, sources or chart; noise stays without a model | accepted | 2026-12-05 | One 8B call instead of a 5–7 s 70B answer for greetings; not yet measured on the gateway |

## AD1 — 70B as default model, 8B as fast option, no thinking variants

- **Context:** the Keera Gateway offers four Apertus v1.5 models:
  `apertus-v1-5-8b` and `apertus-v1-5-70b`, which support tool calls, and
  `apertus-v1-5-8b-thinking` and `apertus-v1-5-70b-thinking`, which reason
  before answering and do not support tool calls. The bot has to pick one of
  five behaviours reliably, return structured output for the router, and
  answer fast enough for a spoken conversation.
- **Options considered:**
  - *8B only:* fastest, but we expect it to follow instructions and produce
    valid JSON less reliably. Not measured yet.
  - *Thinking variants:* too slow for a voice call and no tool calls. Their
    main benefit would be multi-step reasoning, and our arithmetic is done in
    the Python calculator, not in the model.
- **Decision:** `LLM_NAME=apertus-v1-5-70b` is the default.
  `LLM_NAME_FAST=apertus-v1-5-8b` is the fast option. Both are run over the
  test cases and compared in [eval.md](../eval.md). The thinking variants are
  not used.
- **Consequences:** higher latency per answer on a shared gateway (a single
  greeting from 70B took 4 to 10 seconds on 2026-12-04). The model is a
  configuration value ([§8.7](08-crosscutting-concepts.md#87-configuration)),
  so switching the default to 8B needs no code change if the evaluation or the
  demo calls for it. The 8B is also the router of the input flow ([AD4](#ad4--input-flow-guardrails-apertus-8b-router-once-deterministic-output-check)).

## AD2 — Text answer in the caller's dialect, speech output only as an open-weights extra

- **Context:** the challenge asks for a voicebot, but CSS clarified on 4 Dec 2026 that
  answering spoken questions in text is enough. At runtime only Apertus and open-weights
  supporting models are allowed. CSS called an answer in the caller's own dialect "Max Pro"
  and said that ElevenLabs as the bot's voice is not the sovereign solution it wants.
  Details: [resources.md](../resources.md#css-clarifications-on-discord-4-dec-2026).
- **Options considered:**
  - *Voice reply with ElevenLabs:* best dialect voice, but a closed API at runtime breaks
    TC1a and sends answers out of the CSS infrastructure.
  - *Voice reply with an open-weights TTS (e.g. Piper):* allowed, but speaks standard German,
    not the caller's dialect, and costs time we need for the must-haves.
  - *Text only, in standard German:* simplest, but misses "talking the customer language".
- **Decision:** the bot answers in text, in the caller's dialect where Apertus can produce it
  (R9), with standard German as fallback when the dialect is not recognised. Speech output is
  extra E4 in [scope.md](../scope.md), self-hosted open-weights only. ElevenLabs is used only in
  development, for synthetic test audio.
- **Consequences:** the demo shows text answers. Written dialect quality from Apertus varies,
  so the evaluation reports it per dialect. The pitch includes a recommendation how CSS could
  add dialect speech output sovereignly ([scope.md §5](../scope.md#5-pitch-sovereign-speech-output-for-css-to-prepare)).

## AD3 — Speech-to-text model and runtime

- **Context:** the bot must understand spoken Swiss German (plus FR) with open-weights,
  self-hosted models only. Options are listed in `docs/stage-1-speech-to-text.md` section 4.
- **Options considered:** Apertus native audio (gateway support unclear), plain Whisper
  large-v3 (loses dialect), Swiss German Whisper fine-tunes (CSS-7 ranking). Of the
  fine-tunes, `gcoli/whisper-large-v3-swiss-german-mit` is MIT licensed and ships ready
  CTranslate2 and MLX copies.
- **Decision:** use it (option C). CSS-9 tested it on the 10 test audios: key terms,
  amounts and the personal-data request came through in all files, FR included, at
  1.3 to 2.4 s per question on an M2 Pro (`docs/stt/css-9-whisper-swiss-german.md`).
  The runtime is chosen per host (`STT_BACKEND=auto`): mlx-whisper on Apple Silicon,
  faster-whisper (CPU int8 or CUDA float16) everywhere else, including the Docker image.
  Language detection is restricted to de/fr/it because Whisper labels Swiss German as
  Yiddish or Catalan otherwise.
- **Consequences:** output is Standard German, which conflicts with the 4 Dec decision to keep
  dialect information for answers in the caller's dialect (stage-1 doc, AD2): `transcript_raw`
  holds Standard German, not dialect, so it equals `transcript_de`, and
  `gsw` cannot be reported separately from `de`. Amounts sometimes come as number words,
  so `src/stt/amounts.py` parses them. WER per dialect is still open until reference
  transcripts exist. Image size grows by ~3 GB for the weights.
  Speed depends on the runtime: on the M2 Pro, MLX (GPU) takes 2.0 to 2.6 s per question,
  faster-whisper on CPU (int8, 4 to 5 cores busy) about 15 s, which fails S6. The container
  therefore needs an NVIDIA GPU for live use; on a Mac, run natively with MLX (Docker on
  macOS cannot use the Apple GPU). CPU-only fallback to evaluate:
  `gcoli/whisper-large-v3-turbo-swiss-german-mit` (4 decoder layers instead of 32).

## AD4 — Input flow: guardrails, Apertus 8B router once, deterministic output check

- **Context:** a turn must end in one of five behaviours reliably, never invent a fact or an
  amount, and be fast enough for a live call. The flow is in [flow.md](../flow.md).
- **Options considered:**
  - *Router model before and a second model call after Apertus as judge:* more checks, but
    slower, harder to test and harder to explain.
  - *Laya as router:* a small open-weights router, but it is not allowed at runtime. Kept as a
    recommendation for CSS in the pitch.
  - *Another open-weights classifier (e.g. a fine-tuned small encoder):* allowed as a supporting
    model, but needs training data and one more model in §8.6; not worth it for four labels.
  - *Only Apertus with a long prompt:* fewest parts, but the rules (no medical advice, no
    recommendation) would depend on the model following them.
- **Decision:** (1) a deterministic rule catches medical emergencies before any model and points
  to the CSS medical advice line, a doctor or 144; (2) Apertus 8B runs once up front as router
  with constrained output (`structured_outputs` with `choice`: `answer`, `clarify`, `decline`,
  `emergency`), temperature 0 and a few examples, and a low or close confidence (first-token
  logprob) leads to a question; (3) no retrieved source
  means the bot says it has no reliable answer and asks a clarifying question or points to
  official information; (4) all amounts come from the Python calculator; (5) after Apertus a
  deterministic output check verifies that a source is cited, the numbers equal the calculator's
  values and no recommendation is given; on failure Apertus regenerates once, and a second failure
  ends in an answer with explicit uncertainty and a pointer to official information. Handover to a
  CSS advisor is not a routine path; people are involved only in medical emergencies. A caller may
  say personal data, but the bot does not use, repeat or store it: it declines and points to
  customer service (G6, [AD10](#ad10--no-personal-data-and-no-conversation-stored-on-the-server)).
- **Consequences:** the rules can be unit-tested and are easy to explain. One extra model call
  adds latency, to be measured; the 8B is the fast model, so the router call should be short. The
  runtime uses only Apertus (8B router, 70B answer) plus Whisper, which is within the runtime rule
  without needing the mentor's view on supporting models. Tested on the gateway: `apertus-v1-5-8b` supports `structured_outputs` with `choice` and
  returns logprobs ([flow.md](../flow.md#router-call-tested-on-the-gateway-4-dec-2026)); zero-shot
  accuracy is not enough, so few-shot examples are needed. Personal data
  (test case 10) ends in `handover`, set in code by the personal-data check: the bot names customer
  service and myCSS and transfers nothing (decided 4 Dec, CSS-20, CSS-30), in line with hard rule 4.

## AD5 — Chat UI as an Angular Elements Web Component

- **Context:** CSS runs myCSS as an Angular app, wrapped with Ionic for iOS and Android (CSS-31).
  The assistant must drop into it, run standalone for the demo, and load nothing from a CDN.
- **Options considered:** an Angular library fits CSS's codebase best, but ties the widget to
  their Angular version and needs their build to try it. A plain HTML page (like the STT record
  page) is quick, but not embeddable. A framework-free Web Component would be smallest, but CSS
  maintains Angular code.
- **Decision:** an Angular 22 component (standalone, zoneless, OnPush, Shadow DOM) exported as the
  custom element `<css-voicebot>` with `@angular/elements`. Attributes `lang` and `api-base`, event
  `dismiss`. All server calls go through one interface, `ChatBackend`; today `SttChatBackend` posts to
  `/api/stt` and shows the transcription, later an answer-stage implementation replaces it in
  `main.ts`. FastAPI serves the built files at `/widget/` and allows the origins in `CORS_ORIGINS`.
  Look from the CSS-12 Figma mockup.
- **Consequences:** one tag and one script in any host; Shadow DOM keeps Ionic and myCSS styles
  apart. The bundle carries its own Angular runtime (~48 kB gzip), which a library would share with
  the host. Building needs Node (a separate stage in the Dockerfile). The source is Angular, so CSS
  can later lift `src/app/voicebot.*` into their app as a normal component.

## AD6 — Router as a self-contained module with a config switch

- **Context:** the router (AD4) must be easy to add to the main app (Angular SPA, Java backend,
  Python for ML) and its model must be comparable: the 8B is fast but weaker, the 70B better with
  nuance but slower ([CSS-26](https://linear.app/css-hack-apertus-challange/issue/CSS-26)).
- **Options considered:** *router logic inside the answer pipeline* (hard to test, hard to move);
  *Python function only* (the Java backend cannot call it); *separate microservice only* (extra
  deployment for a hackathon).
- **Decision:** a Python package `src/router/` with the function `route(text, history)` returning
  label, probabilities, confidence and an abstain flag, plus a thin FastAPI `APIRouter`
  (`POST /api/route`) for a non-Python caller. Prompt and few-shots in `prompt.json`, settings from environment
  variables, HTTP call injectable for tests. Probabilities come from the first-token logprobs
  (labels split into tokens); below `ROUTER_MIN_CONFIDENCE` or `ROUTER_MIN_MARGIN` the label becomes
  `clarify`, except `emergency`, which is never downgraded. The demo page only consumes the endpoint.
- **Update (4 Dec):** there is no Java backend; the FastAPI backend (`src/answer.py`) calls `route()`
  in process. `POST /api/route` and the demo page run only as the stand-alone service
  `src/router/app.py` (port 8001) and are not mounted in `src/api/main.py`.
- **Router model, run 2 (4 Dec):** 8B and 70B both 96.9 % on 64 held-out examples; 8B 2 costly
  mistakes (decline routed to answer), 70B none, median latency 131 against 405 ms. The 70B was the safer one on this data,
  but **Arber decided on the 8B (4 Dec, 15:47)**: same accuracy, about 3 times faster, no extra
  70B call per turn. The 8B's two costly mistakes (implicit recommendation questions) are covered by
  the deterministic recommendation rule (`src/router/recommendation.py`, switch off with
  `ROUTER_RECOMMENDATION_RULES=false`), not yet measured on the gateway. A third rule (`src/router/inputs.py`,
  guardrails G10-R1..R4, `ROUTER_INPUT_RULES=false`) sends uncomputable numbers (invalid Franchise,
  contradiction, missing bill or Franchise) to `clarify`; with it the 8B routes all 72 synthetic text
  cases and all 10 CSS cases correctly (4 Dec, CSS-47). Since CSS-108 (5 Dec) it also catches numbers
  that cannot be true (G10-R6..R8: Selbstbehalt above CHF 700, own share above the bill, negative amount)
  and answers them with fixed, sourced templates (`IMPOSSIBLE` in `src/safe_templates.py`); the calculator
  checks the same rules (`impossible_input`), so the wording never depends on the 70B. Switching to the 70B:
  `ROUTER_MODEL=apertus-v1-5-70b` ([router-evaluation.md](../router-evaluation.md)).
- **Consequences:** mounting is two lines in `src/api/main.py` or a stand-alone service. Switching
  the model needs `ROUTER_MODEL` only. The 8B is the router (decided 4 Dec); accuracy and latency of both
  models are in [router-evaluation.md](../router-evaluation.md). The keyword rules need extending with real
  wordings, and the abstain thresholds are unproven (they never fired).
## AD7 — CI/CD: GitHub Actions, one environment, one image in GHCR

- **Context:** the team pushes to `main` often under a hard deadline (Sat 14:30); a broken
  `main` must show up within minutes, and judges must be able to run the backend. The live demo
  runs natively on a Mac with MLX (AD3); Docker on macOS cannot use the Apple GPU.
- **Options considered:** dev/staging/prod environments with deploy jobs (no host to deploy
  to, and more config than the team can maintain in two days); Kubernetes (one container and one
  demo do not need it); Docker Hub or another registry (needs extra secrets); no image at all
  (judges would have to build 3 GB themselves).
- **Decision:** GitHub Actions on every push to `main` and every pull request (§7.4). One
  environment: `main`, one image, no GitHub Environments, no Kubernetes, no deploy step. "CD"
  ends at an image in GHCR (`ghcr.io/arber1108/css-hack-apertus-challenge`, tags: commit SHA and
  `latest`), pushed with the built-in `GITHUB_TOKEN` only, only from `main`. CI never runs the
  real STT model (CPU-only runners). Optimisation order: security, then fast CI, then low
  runtime overhead.
- **Consequences:** the image is a portable, reproducible build, not the demo path; on a
  CPU-only host it answers in about 15 s per question (AD3). The GHCR package must be made public
  once by hand. A docs-only change publishes no new image, so `latest` can lag behind `main` by
  docs commits.

## AD9 — Fact-check call in the eval only

- **Context:** CSS-33 wants every answer 100 % correct; the post-checks (CSS-44) are regexes and
  cannot tell whether a sentence is supported by its source. CSS-35 asked whether separate Apertus
  calls (answer, fact checker, guardrail checks) are feasible. One answer turn already takes
  10–15 s (router 8B, calculator input 8B, answer 70B), above the 8 s goal (A8).
- **Options considered:** (1) fact check live on every answer: catches unsupported sentences, but
  adds one more 70B call per answer; (2) fact check in the eval only; (3) separate guardrail calls
  for "no recommendation" / "no medical advice": dropped, the deterministic pre-checks and C-REC /
  C-MED already cover them without a model call.
- **Decision:** option 2 (Piri, 4 Dec). `src/fact_check.py` runs after `src.answer.respond`, only on
  generated texts (`explain`, `calculate`, `recommendation_redirect`), with the cited sources, the
  calculator result and the caller's words (prompt `src/prompts/fact_check.md`). A disagreement
  replaces the answer with the handover template (`certainty` reason `fact_check_disagrees`), so
  the eval scores the gated pipeline; the draft stays in the record. Model by `FACT_CHECK_MODEL`
  (`70b` default, `8b`).
- **Consequences:** no live latency cost. The run reports flagged cases and the extra latency per
  call (`uv run python -m src.fact_check <run.json>`). Measured (eval.md runs 5 and 6, 19 generated
  answers of 35 cases): 70B judge 0 flagged, +1.6 s mean (max 4.6 s) per answer; 8B judge +0.4 s but
  2 false positives (it judged the caller's wrong claim that the answer corrected). Neither found an
  unsupported statement. **Recommendation:** stay eval only; the post-checks and the correctness
  prompt already hold G3 at 100 % on these cases, and a live check would add latency to answers that
  are already 10–20 s. If it ever goes live, use the 70B judge, not the 8B.

## AD10 — No personal data and no conversation stored on the server

- **Context:** a caller may say an insurance number, a name or a diagnosis, and a cost question
  often contains amounts from a bill. Hard rule 4 and G6 forbid accepting or storing personal data,
  but follow-up questions need the earlier turns (CSS-27), and we want to see how the bot behaves
  in real use. CSS-18 researches the Swiss law (revDSG); CSS-30 turns it into the rule for the
  prototype.
- **Options considered:**
  - *Store chat history and user context (a whitelist such as Franchise, age group):* better
    continuity across calls, but needs consent, a Swiss storage location, retention, encryption
    and a way to delete, none of which a hackathon prototype can show credibly.
  - *Log the transcript of real calls:* useful for debugging, but the transcript is exactly the
    personal (and possibly health) data we must not keep.
  - *Store nothing on the server, keep the chat in the browser:* chosen.
- **Decision (Piri, 4 Dec):**
  - **Conversation memory:** only in the widget (browser memory, gone when the page closes). Each
    request carries the last 5 exchanges (AD8); the server uses them for that request and keeps
    nothing. Turns with personal data are replaced before the model call.
  - **Logs:** one line per turn from a whitelist (`turn_log()` in `src/api/main.py`): route,
    router label and confidence, triggered rules, `not_sure_reasons`, pass/fail per check, cited
    source IDs, latency. No transcript, history, answer text, amounts or names; on an error only
    the error type, because a model error message can echo the caller's words. STT logs nothing
    of the audio or transcript; an audio file that ffmpeg cannot read from a pipe is written to a
    temporary file and deleted at once.
  - **Summary to take along (G9):** shown on screen only, never saved.
  - **Uploads:** none (CSS-38); later at most the synthetic sample bills.
  - **Storage location, retention, encryption, deletion:** not needed, because nothing personal
    is stored. Requests go only to Apertus on the Swiss Keera Gateway.
- **Consequences:** no data store to secure, no retention or deletion process, consent (CSS-38)
  covers only processing during the call. We cannot review real conversations; quality comes from
  the test sets (`docs/eval.md`, guardrail eval). Pitch line for CSS scale: "The bot keeps no
  conversation and no personal data. Memory lives in the customer's browser; the server logs only
  which route and which checks ran, and how long it took." Storing history for logged-in myCSS
  users would be a new decision (consent, CSS infrastructure in Switzerland, retention).

## AD11 — Hybrid search by default, full context as fallback

- **Context:** the whole knowledge base made the 70B prompt long (latency, `docs/flow.md`). A
  search step must not lose the right source for the 10 CSS cases.
- **Options considered:** *full context only* (no miss possible, but long prompts, 68/80 on the
  text set); *vector search only* (weak on exact German terms like Franchise); *hybrid BM25 + bge-m3
  with rank fusion* (CSS-50).
- **Decision:** hybrid search, on by default. History: on after the first CSS-53 run (73/80), off again
  when an A/B on one commit showed 63/80 against 72/80 (whole pages listed last; fixed by keeping the
  full-context source order), on again after the A/B with the six new BAG pages (PR 107): 71/80 against
  63/80, 70B median 5.4 s against 7.2 s (`docs/eval.md`). The top 5 pieces in the caller's language plus
  the law, the sample bills and the main page of the language (`_CORE` in `src/answer.py`) go into the
  prompt in the full-context order; short pages with a hit go in whole. `RETRIEVAL=off`, a missing index
  or no hit use the full context (`select_sources`). The caller's text is only a query and is never
  indexed (CSS-52). The server loads the index and bge-m3 at start (`load_search`), so the first caller
  does not wait (~75 s on a laptop).
- **Consequences:** the index (`.search_index/`, not committed) and the `search` dependency group
  must be present where the bot runs; without them it falls back silently and only logs a warning.
  The Docker image downloads bge-m3 in its own stage and builds the index at image build time (offline);
  the image grows by ~2.3 GB and each knowledge change needs a new image.

## AD12 — Spoken answers with Qwen3-TTS, Standard German / French / Italian only

- **Context:** CSS said text answers are enough, and speech output stayed extra E4 (AD2). A voicebot
  that answers aloud is still the natural demo. Only open-weights models may run (TC1a). CSS-19
  compared the open TTS models; CSS-70 built it.
- **Options considered:**
  - *Qwen3-TTS 0.6B CustomVoice* (Apache-2.0): native German, French and Italian, preset voices,
    streaming; MLX build for the Mac. Bake-off on the Mac (M2 Pro, 4 Dec): first audio 0.3 s after
    warm-up, about 2x faster than real time, all amounts heard correctly by our STT.
  - *Kyutai Pocket TTS* (CC-BY-4.0, gated): CPU-friendly fallback; not needed after the bake-off.
  - *Piper SwissDial* (`d41k4n/piper-swissdial`): the only open Swiss German voice, but CC BY-NC 4.0,
    it needs dialect text (a second Apertus rewrite that could change amounts) and the STT cannot tell
    which dialect the caller spoke.
- **Decision:** Qwen3-TTS 0.6B CustomVoice, pinned revision, MLX on Apple Silicon and the official
  `qwen-tts` package on PyTorch elsewhere. **No dialect voice** (Samuel, 4 Dec): the bot speaks
  Standard German, French or Italian, chosen by the language of the answer. Only the checked answer
  text is spoken; numbers, dates and phone numbers are turned into words first and links are not
  read. TTS loads in the background and is optional (`TTS_ENABLED`); without it the widget is silent.
- **Consequences:** ~2.5 GB more weights and PyTorch in the image; TTS on CPU works but is far slower
  than real time, so the live demo runs on the Mac. A typed Swiss German answer is read with the
  German voice. Dialect speech output for CSS would need a commercially licensed Swiss German TTS
  (pitch, [scope.md §5](../scope.md#5-pitch-sovereign-speech-output-for-css-to-prepare)).

## AD13 — Caller mood from a Python pre-check, fixed acknowledgement sentences (CSS-65)

- **Context:** the bot should notice a confused, frustrated or distressed caller and react (CSS-65),
  without a new external service, without logging the emotional state and without slowing the turn.
- **Options considered:** an `emotion` field in the router (the router is a one-token logprob
  classifier, AD6: an extra field breaks its confidence rule); a `tone` field from the 70B answer call
  (no extra call, but fixed and safe replies never reach the model, and prompt rules alone proved
  unreliable on the 70B, eval run 7); a separate 8B classifier call (+~0.4 s per turn); a Python
  pre-check on wording and repeated questions.
- **Decision (Piri, 4 Dec):** Python pre-check (`src/emotion.py`) with four states; reaction with
  fixed sentences in `src/safe_templates.py` (`empathy_*`), not written by Apertus; contact offer from
  the second frustrated turn in a row, at once when distressed; never a live handover (G9).
- **Consequences:** 0 ms and no model in CI; deterministic and testable. Misses subtle tone and
  irony; audio tone is not used. No new model, so nothing new in §8.6. The state lives only in a
  local variable during the request (AD10).

## AD15 — Design standards and a bundled open font (CSS-72)

- **Context:** every screen was styled on its own, with Inter named in the CSS but never shipped, so
  the font depended on the device. The widget must look like it belongs to myCSS, load nothing from a
  CDN (hard rule 1) and the repo is public (hard rule 7).
- **Options considered:** *Museo Sans, the font of css.ch:* closest look, but the exljbris licence
  forbids passing the files to third parties and embedding them in software, so it cannot be in a
  public repo or the bundle. *System fonts only:* nothing to ship, but a different look on every
  device. *Nunito Sans:* SIL Open Font License 1.1, similar rounded humanist shapes, weights 300 to 700
  in one variable file. *Mulish:* also free, a bit lighter and less close.
- **Decision (Alperen, 4 Dec):** Nunito Sans, one variable woff2 (latin subset, 31 kB) inlined as a data
  URL in `main.js` and registered by `frontend/src/app/font.ts`. Colours, spacing, radii, shadows,
  components and accessibility rules are fixed as tokens in `docs/design-standards.md`, mirrored as
  Figma variables and as `--vb-*` custom properties in `tokens.css`.
- **Consequences:** same look on every device, still one script tag to embed and no extra font
  request. The bundle grows by about 41 kB. A host with a strict `font-src` policy must allow `data:`.
  CSS can swap in Museo Sans with its own licence by overriding `--vb-font`.

## AD16 — Past chats saved in the browser only

- **Context:** users want to see their past chats, reopen one and continue it, like the chat list
  in Claude Desktop (CSS-66, asked by Alperen). AD10 keeps the chat only in browser memory, so it is
  gone when the page closes. The server must still store and see no conversation (AD10, hard
  rule 4). CSS-18 (Swiss law on storing conversations, `docs/data-protection.md`) found that
  browser-only storage with consent fits the DSG and FMG Art. 45c.
- **Options considered:**
  - *Cookies (first idea):* the browser sends every cookie to our server with each request, so
    saved chats would reach the backend and any proxy log on every call, which breaks AD10. A
    cookie holds about 4 KB, and one answer with sources is often larger.
  - *Server-side storage per user:* needs login, a Swiss data store, retention, encryption and a
    deletion process (the "new decision" AD10 names for logged-in myCSS users). Too much for the
    prototype and against AD10.
  - *`IndexedDB`:* stays in the browser and holds more, but needs an async API or a library for a
    few kB of JSON.
  - *`localStorage`:* chosen. Stays in the browser, is never sent to the server, holds several MB
    per origin, synchronous and dependency-free.
- **Decision (Alperen, 4 Dec, CSS-66):**
  - The widget saves each chat after every finished answer, in `localStorage` under the key
    `css-voicebot:chats:v1` (prefix so it does not collide with the host app, e.g. myCSS on the same
    origin). Behind one interface, `ChatStore` (`frontend/src/app/chat-store.ts`), so the storage can
    be swapped; the attribute `save-chats="off"` turns it off (memory only, as under AD10).
  - Saving starts only after "Accept" in the consent banner (CSS-38), whose text now says that chats
    are saved on this device. With "Decline" nothing is saved and no saved chat is shown.
  - What is saved: finished exchanges (question and answer with sources, calculation, factors and
    the summary to take along). Pending and failed turns are left out. A question the bot flagged as
    personal data (STT flag or the G6 handover) is saved as a placeholder
    (`[entfernt: persönliche Daten]`), never in its original wording.
  - Limits: at most 20 chats, none older than 30 days; older ones are removed when the list is read
    or a chat is saved. If the storage is full, the oldest chats are dropped.
  - The list of past chats is its own element, `<css-voicebot-history>`, on the page that opens the
    assistant (Figma screens 1 to 1d): the 3 newest chats, unfolded all of them in groups (today,
    this week, older) with a search field. The assistant itself has no list; the page opens it with
    `chat-id` to continue a chat. Both elements share the `ChatStore`; a `window` event
    (`css-voicebot:chats-changed`) keeps the list fresh.
  - Search (`chat-search.ts`) runs in the browser only: every word of the query must be in the chat
    (title or any message), case and accents are ignored, beginnings and parts of words match, title
    hits rank above text hits, then newest first. No index, no library: at most 20 chats.
  - The user can delete one chat or all chats (second click confirms) in the unfolded list, where a
    note says that chats are saved only on this device.
  - Continuing an old chat sends only the last 5 exchanges with each question, as before (AD8).
  - **Consent memory (CSS-165, Alperen, 5 Dec):** the same way (`localStorage`, not a cookie, which
    would reach the server) the widget remembers "Accept" of the consent banner, so it does not ask
    on every open. One record under `css-voicebot:consent:v1`: `{"version", "acceptedAt"}`, nothing
    else. Valid only while `version` equals `CONSENT_VERSION` (next to the consent texts in
    `frontend/src/app/i18n.ts`; a text change bumps it, so everyone is asked again for the new
    wording) and for at most 12 months (`CONSENT_MAX_AGE_MS`), so consent is renewed at least yearly.
    "Decline" stores nothing. Blocked or corrupt storage counts as no consent (memory for that visit
    only). Behind `ConsentStore` (`frontend/src/app/consent-store.ts`, injection token
    `CONSENT_STORE`). "Zustimmung widerrufen" on the transparency screen deletes the record and all
    saved chats (they were saved under that consent), resets the chat and shows the banner again.
    **CSS-188 (Alperen, 5 Dec):** the same two values also go into a first-party cookie
    `css_voicebot_consent` (path `/`, SameSite=Lax, 12 months, Secure on https), because
    `localStorage` is per port and the demo runs on several ports of one host; a cookie is shared
    by all of them. Either copy counts; withdrawing deletes both. The browser sends the cookie to
    our host: it holds no personal data and the server neither reads nor logs it.
- **Consequences:** nothing changes on the server: no new endpoint, no chat cookie (only the consent cookie of CSS-188, ignored), `turn_log()`
  unchanged. The summary to take along (G9) is now saved in the browser as part of the chat
  (it holds no personal data, C-PII). The chats are plain text on the device: anyone with access to
  that browser profile can read them until they are deleted or expire. That is the reason for the
  consent text, the 30-day limit and the delete buttons. CSS-18 (`docs/data-protection.md`) found
  no further legal step for browser-only storage; for myCSS, logged-in users on shared devices may
  need it off (`save-chats="off"`), and server-side memory would be a new decision.

## AD17 — English callers get English answers

- **Context:** CSS asked for a multilingual bot. Until 5 Dec an English question got a short standard
  German answer plus the customer service number (G11 fallback, 4 Dec), which is unfriendly for
  expats and students in Switzerland.
- **Decision (Samuel, 5 Dec, CSS-77):** English is a fifth input language next to Swiss German,
  German, French and Italian. `respond()` detects English (`detect_english`) and answers in English;
  every fixed reply has an English text with the same phone numbers and sources as the German one;
  the router has English few-shots; the post-checks know English words; Qwen3-TTS reads English with
  the voice Serena at tempo 1.15 like the other languages; the widget switches its labels to English
  when an answer comes back in English (no new button in the header, so the Figma layout stays).
- **Sources:** there are no English pages in `src/knowledge/`. English answers translate the facts and
  cite the German (or French) source IDs; `source_language("en") == "de"` picks them.
- **Consequences:** no new model, no new licence. English amounts may be written `CHF 2,500`; the
  number checks and the STT amount parser read this as 2500. The STT model is a Swiss German
  fine-tune: its English accuracy is not measured yet (risk R9).

## AD18 — Charts: the backend sends numbers, the widget draws (CSS-82)

- **Context:** a picture of the cost split explains Franchise and Selbstbehalt faster than text
  (demo moment). Letting Apertus write chart code (Mermaid, Vega, SVG) is flexible but slow, and the
  model could invent numbers, which breaks rule 5 (all arithmetic in Python) and the C-NUM check.
- **Decision (Arber, 5 Dec):** the answer JSON gets a field `chart` (format in
  [stage-2 §6.1](../stage-2-answer-and-speech.md#61-chart-data-css-82)). `src/chart.py` picks the
  type from the route of the checked answer, not the model: `split` for `calculate` (numbers copied
  from the calculator result), `curve` for an `explain` answer about Franchise / Selbstbehalt (law
  parameters only, the widget computes the points). Every other route, and every answer the post-checks
  or the fact check replaced, gets `chart: null`.
- **Consequences:** no new model and no extra latency. The curve shows one Franchise only, the caller's
  own or the ordinary one marked as example (`beispiel: true`), so it never invites a comparison (G1).
  The widget (CSS-83/84) needs a chart component; more scenarios are backlog (CSS-87).
- **Curve (CSS-84):** `frontend/src/app/chart-curve.ts`, inline SVG with the `--vb-*` tokens, no chart
  library (no CDN, small bundle). Points from `paid(k)` in the widget, checked against the calculator cases in
  `chart-curve.spec.ts`.
  Interactive (CSS-85): a cost slider and tap / drag on the chart; only the costs move, the Franchise stays
  fixed, so the chart never offers a Franchise choice (G1).
- **Hospital stay and interactive bar (CSS-87, Arber 5 Dec):** of the backlog scenarios the hospital stay was
  built first (builds on the bar, frequent question). The calculator adds the Spitalbeitrag (CHF 15 per
  chargeable day, KVV Art. 104) when the caller names a stay; the days and the exemptions (child, education up
  to 25, maternity) are read **by rule** from the caller's words (`src/hospital.py`), not by the 8B, because
  they decide an amount (G4). The bar shows it as its own block. The bar is interactive like the curve: sliders
  for the bill amount and the days, recomputed in the widget from the `*_vorher` balances with the
  calculator's formula; the Franchise stays fixed (G1).
- **More scenarios (CSS-87, Alperen 5 Dec):** three more chart types, all on the existing routes (no new
  route, no prompt change, so the answer text stays the same): a year bar inside the split card when the caller
  named earlier bills, `jahr` for «how much can I pay at most?», `alter` (children vs. adults) and
  `mutterschaft` (when cost sharing stops in pregnancy) on `explain`. Picked by rule from the caller's words in
  a fixed order (maternity, age groups, maximum, curve). The year bar's numbers come from the calculator
  (`year_status`, the split result); the age curves use each group's ordinary Franchise only, so they explain
  the law for two age groups and never set two Franchises a caller could choose between (G1); the maternity
  timeline carries the weeks of KVG Art. 64 para. 7 and the 2027 rule. Out of scope for the year bar on
  purpose: models, 40 % medicines, the hospital contribution, families and questions that state their own
  amount (a wrong maximum must not look confirmed). Built in code before the Figma frames (Figma quota used up
  on 5 Dec, Alperen chose code first; frames are a follow-up).

## AD19 — "Einfacher erklären" as a style flag

- **Context:** CSS-81 asks for a button that re-explains an answer in simpler words with the same
  facts. The first idea was to append "explain in simpler terms" to the user's last question.
- **Decision (5 Dec):** a style flag instead. The widget sends the same question again with
  `"style": "simple"`; the backend runs the normal pipeline and only adds a fixed brief to the answer
  call (`_STYLE_BRIEF` in `src/answer.py`, close to the CSS-65 brief for a confused caller, but it keeps
  every fact and limit). The history is the one from before the question (AD8: bot answers are not
  sources). Reusing the first answer's sources and calculator result without a second search was
  considered: the widget does not keep the retrieved pieces or the raw calculator output, and a
  second endpoint would need its own checks, so it was left out for the hackathon.
- **Why not a changed question:** the added sentence would go through the router, the search and the
  personal-data check, could change the behaviour or the sources, and would show up in the chat and
  the history.
- **Consequences:** every guardrail runs on the simpler answer; only `simple` is accepted (422
  otherwise); the turn log gets the style value only. Cost: one more router + answer call per tap.

## AD20 — Stream the answer sentence by sentence behind the sentence checks (CSS-62)

- **Context:** without streaming the caller waits for the whole 70B answer (median 7.8 s, max 16.2 s
  per question, Lauf 9) with nothing on screen. The post-checks (`src/guardrails.py`) and the certainty
  gate need the complete answer JSON, and a wrong sentence must never stay on screen.
- **Options considered:** *buffer everything* (safe, but no gain); *stream every token unchecked and
  delete the text when a check fails* (fastest, but a recommendation or an invented amount is visible
  for seconds); *stream only the first sentence* (little gain for long answers); *stream whole
  sentences that pass the checks that work on single sentences* (chosen).
- **Decision:** the 70B is called with `stream: true` (`Llm.stream_call`). `src/answer_stream.py` reads
  the growing `answer_text` out of the unfinished JSON and releases only complete sentences, and only
  when all text so far passes C-REC, C-MED, C-BIND, C-PII, C-HAND, C-LANG and C-NUM. The first failing
  sentence stops the stream for that turn. The full answer then goes through every check (also C-SRC,
  C-LEN, C-ASM, the certainty gate and the regeneration) and is sent as the `final` event, which
  **always replaces** the streamed text in the widget. Fixed replies (medical, personal data, handover,
  clarify, out of scope) send only `final`. Only the first draft is streamed; a regeneration is not.
  HTTP: `POST /api/answer/stream`, events `text`, `final`, `error`; `POST /api/answer` is unchanged.
- **Consequences:** the checks that need the whole JSON (C-SRC, C-LEN, C-ASM) only run at the end, so
  the caller may read sentences that are then replaced (by the trimmed answer, the regenerated one or
  the handover template). When the draft is written again (in 4 of 80 text-set cases, about +6 s), the
  server first sends a `reset` event: the widget clears the streamed text and shows "Ich prüfe die
  Antwort nochmals …" until `final` arrives (CSS-98); the second draft is not streamed. The log line
  gets `first_text_ms` and nothing else (AD10). Time to first word is measured in `docs/eval.md` (CSS-97).

## AD21 — Opt-in Swiss German answers (CSS-133 experiment)

- **Context:** CSS wants answers in the caller's own dialect (AD2). Spoken Swiss German reaches the
  answer step as Standard German text (AD3), so the bot cannot hear which dialect was spoken. A caller
  who *writes* Swiss German already gets Swiss German fixed replies and an answer brief (CSS-92/94).
- **Decision (Piri, 5 Dec):** an experiment, off by default: `ANSWER_DIALECT=gsw` or the request field
  `dialect: "gsw"` sets the same dialect flag as a Swiss German caller, so every check runs unchanged.
  French, Italian and English are untouched. There is no Swiss German voice (AD12): since CSS-180 a Swiss
  German answer carries `dialect: "gsw"` and its "Anhören" is greyed out instead of read in Standard German. In the widget the
  switch "Mundart (experimentell)" sits on the info page, always shown there (Samuel, 5 Dec; until then only
  with `?dialect=1`), off by default and not stored.
- **Consequences:** with the switch off the prompt and the answer are identical to before (test). Results
  of the experiment: [eval.md](../eval.md#dialect-experiment-css-133).

## AD22 — Synthetic PDF demo only

The user chose to begin with the two challenge PDFs, while keeping photos and
other bills for later. A general upload endpoint would conflict with G6 and AD10.
The UI states that only the two samples may be selected, and the API requires
their synthetic header and layout. The endpoint reads
bounded JSON into memory rather than using multipart spooling. `pypdf` reads the
text; the Python calculator reconciles printed totals and the annual balance.
Apertus remains the router and answer model, but it sees only labelled amounts,
the question, calculator output and sources. The detailed sample source is replaced
by a numeric-only source on this path. The code and HTTP contract are in
[file-upload.md](../file-upload.md). Real bill support requires a separate decision.

## AD24 — Smalltalk as a fifth router label, answered by a guarded 8B sentence (CSS-156/157)

- **Context:** smalltalk («was geht», «Hoi zäme», «Merci vielmal!», «ça va?») was routed `answer`; the 70B then
  wrote 5 to 7 s about Franchise and Selbstbehalt (all 10 sentences S1–S10 in the experiment without router,
  one even handed over). Fixed texts per greeting sound stiff; free 70B text is slow and may state facts.
- **Decision (Arber, 5 Dec):** the 8B router gets a fifth label `smalltalk`. Such a turn skips search,
  calculator, 70B and fact check: Apertus 8B writes one short sentence in the caller's language, the code
  appends a fixed hint question, and a guard in code (not the model) falls back to a fixed text when the
  sentence holds a number, amount, topic, medical, recommendation or technical word, is too long, in another
  language, or the call fails or takes longer than `SMALLTALK_TIMEOUT_S` (5 s). Noise (`src/noise.py`) stays
  without a model; a greeting in front of a real question stays `answer`/`clarify` (prompt plus a topic-word rule in code).
- **Consequences:** about one 8B call instead of a 70B answer for smalltalk; no sources or chart on this route.
  The model sentence is free text, so it can only be friendly words: everything factual is either blocked by
  the guard or comes from the fixed hint. Code: `src/smalltalk.py`, `src/router/core.py`; tests
  `tests/test_smalltalk.py`; eval `src/smalltalk_eval.py` ([router-evaluation.md](../router-evaluation.md#smalltalk-label-css-156-5-dec)).

## AD25 — Live pipeline view as an opt-in in-memory event stream

- **Context:** for the pitch and for debugging, the team wants to see how a real question moves through the
  pipeline (guardrails, router, calculator, search, 70B, checks) while the widget is used, not only the log line.
- **Decision (Arber, 5 Dec):** `respond()` calls `src/trace.py` at each stage (`emit(...)`); the API marks each
  turn (`trace.turn`/`begin`/`end`) and serves the events as server-sent events at `GET /api/trace` and the page
  `GET /pipeline`. Off unless `PIPELINE_TRACE=1` (both routes answer 404). No buffer, file or log: an event no
  page listens for is dropped at once.
- **Consequences:** while the flag is on, an open page sees the caller text and the answer text of every turn
  (needed to show real questions), so the flag stays off outside demos (AD10, G6). With the flag off `emit` is a
  no-op and nothing changes for the widget. Code: `src/trace.py`, `src/api/static/pipeline.html`; tests
  `tests/test_trace.py`; manual page `manual_tests/pipeline.py` (fake Apertus).

---

[← 8. Cross-cutting Concepts](08-crosscutting-concepts.md) · [Overview](README.md) · [10. Quality Requirements →](10-quality-requirements.md)
