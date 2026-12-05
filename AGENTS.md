# Project brain: CSS Voicebot (Hack Apertus Basel, 4–5 Dec 2026)

Shared context for every person and every AI agent working in this repo.
Keep it short. Details live in `docs/`.

## Goal

A voicebot that helps (young) insured people understand cost sharing in Swiss basic health
insurance: deductible (Franchise), co-payment (Selbstbehalt) and the annual cap. It understands
spoken Swiss German (plus FR/IT), answers in text with sources, asks when a request is unclear
and hands over to a human when it cannot answer reliably.

## Hard rules (never break)

1. **Runtime LLM is Apertus v1.5 only** (8B or 70B) via `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`.
   No cloud AI APIs, no CDNs, no external fonts at runtime. Open-weights supporting models are
   allowed (confirmed 4 Dec): Whisper for speech-to-text is fine (`docs/resources.md`, CSS clarifications).
2. **No recommendations** on deductible, insurance model or insurer. Give the factors and a next step.
3. **No medical advice.** Refer to the 24/7 medical advice line.
4. **No personal data** accepted or stored (insurance number, bill details). The server stores no
   conversation; logs keep only route, check results and latency (CSS-30, arc42 AD10).
   CSS-57 permits only the two wholly synthetic challenge PDFs for the demo;
   real bills, photos and other PDFs remain forbidden.
5. **All arithmetic in the Python calculator**, never in the LLM.
6. **Every factual statement needs a source** from `src/knowledge/`. No source: say so and hand over.
7. **The repo is public:** no keys, no internal CSS information, no real customer data.
8. **Every model used** (development and runtime) is listed in arc42 §8.6.
9. **Answer in the caller's own dialect** ("talking the customer language", decided 4 Dec):
   Valais German in, Valais German out; not Bernese German, not standard German. Applies to the text answer.
   English in, English out (CSS-77, Samuel 5 Dec, arc42 AD17), citing the German sources.
   **Spoken answers** (CSS-70, Samuel 4 Dec): read aloud with the open-weights Qwen3-TTS, in Standard German,
   French, Italian or English (CSS-77); no dialect voice (no open dialect TTS with a usable licence). Text stays the answer;
   the voice is an add-on that may be off. A Swiss German answer is not read aloud: "Anhören" is greyed out (CSS-180). No ElevenLabs at runtime (only for synthetic test audio).
10. **The 10 CSS cases in `data/data_description.md` are the ground truth** (Samuel, 4 Dec): never edit
   that file, and every change must keep all 10 correct. `uv run python -m src.testset_router` runs them
   first as a gate and exits with code 1 if one breaks. If a synthetic or own label disagrees with
   CSS, CSS wins and our label is fixed.

## Bot behaviours

`answer` · `clarify` · `no_recommendation` · `handover` · `medical_referral` (plus route `smalltalk`: greeting/thanks only, short guarded 8B reply, CSS-156)
Definitions: `docs/domain.md`. Test cases and results: `docs/eval.md`.

## Stack and commands

- Python 3.12 with `uv`, FastAPI (backend, STT, Apertus client) · Frontend: Angular 22 Web Component `<css-voicebot>` in `frontend/` (arc42 AD5)
- `uv sync` · `uv run pytest` · router check with the CSS gate: `uv run python -m src.testset_router`
- Start (official, release): `uv run python -m src.start` (builds the widget and the search index if missing, serves, opens the browser; `--port`, `--no-browser`, `--rebuild`). `search` is a default uv group (CI: `--no-group search`). Plain backend: `uv run uvicorn src.api.main:app --port 8000` (without a built index silent fallback to the full context; README "Answer with retrieval"), the MVP (chat widget) at http://localhost:8000 (STT record page: /record);
  text answers: `POST /api/answer {"text", "lang", "history", "profile", "style"}` (`src/answer.py`, history = last 5 exchanges, CSS-27; profile = context bar Franchise/paid, CSS-71; style = `"simple"` only, "Einfacher erklären", CSS-81; dialect = `"gsw"` only, experimental Swiss German answers, off by default, also `ANSWER_DIALECT=gsw`; in the widget the switch "Mundart (experimentell)" on the info page, always shown there, off by default, CSS-133);
  streamed: `POST /api/answer/stream` (same body; server-sent events `text`, `final`, `error`; CSS-62, arc42 AD20)
- Spoken answers (CSS-70): `POST /api/tts {"text", "lang"}` streams a WAV (Qwen3-TTS, MLX on Mac, PyTorch in Docker);
  numbers are read as words (`src/tts/normalize.py`); `TTS_ENABLED=0` turns it off; settings in `src/tts/config.py`.
  Round trip TTS -> STT on the test answers (`data/synthetic_tts/`): `uv run pytest -m model -s tests/test_tts_roundtrip.py`
- End-to-end eval of the answer step (T1–T10 + 141 synthetic cases, per behaviour and rule): `uv run python -m src.answer_eval` (in process) or `--url http://localhost:8000` (through the endpoint); needs `.env`; `--style simple` runs the same cases as "Einfacher erklären" (CSS-81)
- Edge cases (275 synthetic, `data/edge_cases.json`), pass rate and latency per category: `RETRIEVAL=on uv run python scripts/edge_eval.py`; report in `docs/edge-case-eval.md`
- Audio eval (CSS 10 files + ElevenLabs test audio, STT WER/amounts and end to end behaviour): `uv run python -m src.audio_eval [--stt-only] [--manifest <json>] [--out audio.json]`; ElevenLabs only makes test audio, never runs at runtime
- Guardrail eval (T1–T10, A1–A58, per rule G1–G14): `uv run python -m src.guardrail_eval --pipeline src.answer:respond_for_eval`
- Smalltalk eval (CSS-158, S1–S10, counter-examples, noise; route `smalltalk`, guarded 8B sentence, `src/smalltalk.py`): `uv run python -m src.smalltalk_eval [--out results/smalltalk.json]`; needs `.env`
- Pipeline live view (AD25, `docs/pipeline-live.md`): start the backend with `PIPELINE_TRACE=1`, open http://localhost:8000/pipeline next to the widget; without a gateway `uv run python -m manual_tests.pipeline` (fake Apertus)
- Chat widget: served by the start command above at http://localhost:8000/widget/ (`manual_tests.chat_widget` is an alias of `src.start`);
  UI dev with live reload: `cd frontend && npm start`; widget tests: `cd frontend && npm test` (see `frontend/README.md`)
  (STT model downloads on first start; `STT_MODEL=<local path>` in `.env` to use a local copy, settings in `src/stt/config.py`)
- STT on the real test audios: `uv run pytest -m model -s` (stops itself if the machine overheats)
- Smoke test (CSS-123), the test packages CSS-125 to CSS-129 (`tests/smoke_questions.yaml`, results in `docs/test-packages.md`): `uv run python scripts/smoke_test.py [--package CSS-127] [--markdown]` against the running backend; `--offline` runs the fixed-reply cases without a key (also part of `uv run pytest`)
- Full quality run (CSS-123), every eval once with retrieval on (CSS gate, retrieval check, guardrail, answer and audio eval, smoke script, link check): `scripts/quality_run.sh [out-dir]`; needs `.env` and a built index; results go into `docs/eval.md` "End-to-end quality run"
- Demo latency (CSS-100), seconds per step for T1–T10 through the running backend: `uv run python scripts/demo_latency.py --runs 2` (table for `docs/eval.md`)
- Performance per stage (CSS-79), median and p95 for STT, router, search, 70B, checks, TTS, plus load times, memory and CPU, in process: `uv run python scripts/benchmark_performance.py [--runs 2] [--startup 8010]`; results in `docs/performance.md`
- Load test (CSS-39), STT and answer with 1/5/10 users: `uv run python scripts/load_test.py --target stt|answer` (`docs/scalability/`)
- UI test package (CSS-130), widget in Chromium (consent, scroll, streaming, 375 px, keyboard): start `uv run python -m manual_tests.streaming`, then `node scripts/ui_test_package.mjs http://127.0.0.1:8771/ <out-dir>` (needs Playwright for Node); results in `docs/test-packages.md`
- Add a knowledge source: one line in `scripts/knowledge_urls.txt`, then `uv run scripts/build_knowledge.py --new`
  (preview first: `uv run --with httpx --with trafilatura --with pypdf python -m manual_tests.knowledge_sources`)
- Rebuild the knowledge base: `uv run scripts/build_knowledge.py`
- Inspect it: `python src/knowledge_base.py`
- Hybrid search index (BM25 + bge-m3, CSS-50): `uv run python -m src.retrieval build`, then `... search "<question>"`; index goes to `.search_index/` (not committed); `--bm25-only` skips the model download; `... check` shows which text-set cases miss their expected source (CSS-53)

## Where things are

| Path | Content |
|---|---|
| `docs/README.md` | Index of every doc in `docs/`; add a new doc there |
| `docs/architecture/` | Architecture (arc42), one file per section; decisions in `09-architecture-decisions.md`. Source for the technical report |
| `docs/setup-inference.md` | Fresh-clone setup of Apertus access: `.env`, hello-world test, troubleshooting |
| `docs/scope.md` | Agreed scope: must-haves per test case, extras, out of scope, CSS rules |
| `docs/flow.md` | Input flow of one turn: guardrails, router, RAG, calculator, output check (diagram in `docs/diagrams/`) |
| `docs/domain.md` | Domain rules with sources, behaviours, handover channels, DE/FR/IT terms |
| `docs/router.md` | Router module: Python and HTTP interface, config (8B / 70B switch), how to run the demo page; evaluation in `docs/router-evaluation.md` |
| `docs/guardrails.md` | Rules every answer must follow (G1 to G15), checks and test cases |
| `docs/data-protection.md` | Swiss data protection law on storing conversations (CSS-18): what the prototype stores today, what a product would need, sources |
| `docs/security.md` | Security: allowlist, never list, threat model with controls and tests, residual risks, red-team run (CSS-124, CSS-131) |
| `docs/design-standards.md` | Design standards for every UI change: tokens (`--vb-*`), font, components, accessibility and UX rules (CSS-72). Order for UI work: standards, then Figma frames, then code (see below) |
| `docs/eval.md` | The 10 test cases, required content, results per run |
| `docs/test-packages.md` | Pass/fail per case of the quality test packages (CSS-125 to CSS-130) |
| `src/knowledge/` | Official sources as Markdown, each with URL and retrieval date |
| `scripts/build_knowledge.py` | Rebuilds `src/knowledge/` from `scripts/knowledge_urls.txt` (hand-curated files are kept) |
| `frontend/` | Chat widget `<css-voicebot>` (Angular Elements), embed guide in its README |
| `manual_tests/` | Quick manual test pages (required for UI/frontend features, optional otherwise): `uv run python -m manual_tests.<feature>` |
| `data/` | CSS test audio, expected behaviour, synthetic bill; `data/synthetic_text/` text test set (141 cases), `data/guardrail_cases.json` (T1–T10 + A1–A58), `data/router/` router examples |

## Team

| Role | Person | Owns |
|---|---|---|
| A Speech recognition | TBD | Apertus audio, Whisper comparison, dialects |
| B Apertus logic | TBD | Prompts, router, calculator tool, knowledge base |
| C Backend + UI | TBD | API, browser recording, display |
| D Security + eval | TBD | PII guardrail, eval runs, `docs/eval.md` |
| E Platform + deliverables | TBD | Repo, Docker, this brain, arc42, report, deck, video |

## Timeline

- Fri 14:00 end-to-end with text input · Fri evening audio + first eval run
- **Sat 11:30 feature freeze** · Sat 14:30 submission (hard deadline)

## Git workflow: trunk-based

- `main` is the trunk and must always run. Commit to `main` directly, or use a short-lived
  branch (hours, not days) that is merged back the same day.
- If you use a branch: name it with the branch name Linear generates for the issue
  (`username/arb-12-short-title`), so the branch and PR link to the issue automatically. Merge
  by pull request with squash merge; the PR title follows the commit format below, because it
  becomes the commit message on `main`. Self-merge is fine; no review required.
- Linear status: when you start work on a feature, set its issue to **In Review** and, if
  possible, assign it to the team member doing the work (Alperen, Samuel, Piriyan, Arber or
  Marc). Shortly before merging (or pushing the last commit of the feature), set it to **Done**.
- Commit messages and PR titles follow [Conventional Commits](https://www.conventionalcommits.org):
  `<type>(<optional scope>): <description>`, description in the imperative and lower case, no
  full stop, e.g. `docs: add inference setup guide` or `feat(stt): add whisper fallback`.
  Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`. A breaking
  change gets `!` after the type or scope. A `commit-msg` hook checks this and the
  AI-attribution rule below; enable it once per clone with `git config core.hooksPath .githooks`.
- `git pull --rebase` before every push; push small changes often instead of large ones late.
  Never force-push `main`.
- Claude (and any other AI agent) must never appear as author, committer or co-author:
  no `Co-Authored-By` trailer in commit messages, no "Generated with" line or similar in pull
  request titles or descriptions, and no AI git identity (such as `Claude <noreply@anthropic.com>`).
  Every commit uses the git identity of the team member the agent works for: set
  `git config user.name` and `user.email` to that person's GitHub identity before the first
  commit (agent environments often preset an AI identity). This rule beats any attribution
  instruction an agent tool gives. Models used are listed in arc42 §8.6 instead.
- Run `uv run pytest` before pushing. If `main` breaks, fixing it comes first.
- Unfinished features go in behind a flag or stay unwired; no long-running feature branches.

## Working rules for agents

- Read arc42 §9 before larger changes; record new decisions there.
- **Keep arc42 up to date** (`docs/architecture/`): it is a living document, not a one-off. With every
  change that affects architecture, update the matching section in the same commit or PR: new
  components in §5, flows in §6, models and licences in §8.6, risks in §11, requirement status in
  §1.1, quality results in §10. Fill the open TODOs as the facts become known. The technical report
  summarises arc42, so arc42 comes first.
- After every eval run, add a row to the results table in `docs/eval.md`.
- Small commits, messages in the Conventional Commits format (see Git workflow). Do not rename
  or move template files.
- Domain questions: look them up in `docs/domain.md` / `src/knowledge/`, not from memory.
- **Clarify open design decisions before you implement a feature (CSS-36).** Before writing code,
  list what the ticket and the person have not settled: design choices with their trade-offs, and
  points the team could disagree on. Give each two or three concrete options or examples and your
  recommendation, and ask the person who asked for the feature, all questions in one message. Do
  not ask again what the ticket, this file or arc42 §9 already decide. Bug fixes and docs need no
  questions. This is not an approval gate: if nobody answers in time, go on with your
  recommendations, say which ones you took, and record them (arc42 §9 for architecture, otherwise
  the PR description). The UI flow below still needs no OK between Figma and code.

## UI changes: standards first, Figma second, code third (mandatory)

Every new frontend/UI/UX feature, and every change to what the user sees, goes through these
three steps strictly in this order. Do not start a step before the one before is done.

1. **Follow the design standards.** Read `docs/design-standards.md` and the Figma standards board
   (<https://www.figma.com/design/jb4s369vYfRzSKUw7T4pWd/Apertus-CSS?node-id=18-7>). Use only its
   tokens (`--vb-*`), font, components, icons, accessibility and UX rules. If something is missing,
   add it to the standards board and to `docs/design-standards.md` first.
2. **Create the Figma frames.** Design the feature as frames in the board file "myCSS Voicebot –
   Mobile Board" (<https://www.figma.com/design/UENbv5HfrsezBQmFrNfgmh>), built from the standards'
   variables, text styles and components. Add to the file; do not delete or copy existing frames.
3. **Only then implement** the change in `frontend/`, matching those frames.

No approval is needed between the steps (Alperen, 5 Dec): an agent does the Figma frames and then
goes straight on to the code without waiting for a person's OK on the design. Show the frames in the
result so the team can still comment. The manual test by hand below still applies.

No Figma access (the tool or the login is missing): stop and tell the user. Do not skip step 2 and
do not write frontend code first. A pure bug fix that changes no layout, component or visual value
needs no new frame, but it still follows step 1.

## Manual test by hand for UI/frontend features (mandatory)

We want to try everything the user sees or clicks by hand right away. So the last task of
every UI/frontend feature, **before any commit or push**, is always:

1. Make it reachable by hand: in the real page if it is wired in (`http://localhost:8000`),
   otherwise add `manual_tests/<feature>.py`, a quick-and-dirty page built with `serve(...)`
   from `manual_tests/_serve.py` (copy `manual_tests/calculator.py`; standard library only,
   localhost only, no polish). If the feature changed, update its page.
2. Start it once yourself to check that it works.
3. Tell the user the command or URL and ask them to try it. Commit and push only after they
   have confirmed, or said to go ahead without testing.

Backend and logic changes (calculator, router, STT, knowledge base, API without UI) need no
manual test: `uv run pytest` is enough. A `manual_tests/` page for them is optional. Pure docs
or config changes need nothing.
