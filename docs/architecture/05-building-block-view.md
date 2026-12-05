# 5. Building Block View

## 5.1 Whitebox: overall system

> The top-level decomposition — the boxes inside the boundary drawn in §3 and
> what each is responsible for. Keep this to one level; nest deeper levels
> below only where a block is genuinely complex.

Diagram: [overview §2 Building blocks](overview.md#2-building-blocks); one turn through the blocks:
[overview §3](overview.md#3-one-turn-from-question-to-checked-answer).

| Building block | Responsibility | Interfaces | Source |
| --- | --- | --- | --- |
| Chat widget `<css-voicebot>` | Chat UI: record audio (no audio file upload since CSS-113), type, attach one of the two sample PDFs, show replies, read answers aloud (automatically, "Anhören"/"Stopp" under each answer, `stopAudio()` for barge-in), sources of an answer in a pop-up behind "Quellen (n)" (a layer inside the widget, rest inert, CSS-78), context bar for Franchise and amount paid (CSS-71), cost bar and curve (CSS-83, CSS-84), "Einfacher erklären" button (CSS-81), streamed answers (CSS-96), consent banner (CSS-38; "Accept" remembered in the browser only for the current consent version and at most 12 months, withdraw on the transparency screen: `ConsentStore`, `localStorage`, CSS-165, AD16), DE / FR / IT / EN; past chats saved in the browser only (`ChatStore`, `localStorage`, AD16), listed and searched by `<css-voicebot-history>` | HTML custom element (`lang`, `api-base`, `save-chats`, `chat-id`, event `dismiss`); HTTP to the API | `frontend/` |
| HTTP API | Entry point for the widget; CORS; serves the widget at `/widget/` | `POST /api/stt`, `POST /api/answer`, `POST /api/answer/stream` (server-sent events, AD20), `POST /api/tts`, `GET /health` | `src/api/` |
| Speech to text | Audio to the stage-1 JSON (transcript, amounts, personal-data flag) | `SttService.transcribe(bytes)` | `src/stt/` |
| Text to speech (CSS-70) | Reads a checked answer aloud: numbers, dates and phone numbers to words, links and markdown removed, sentence by sentence on one worker thread, stops when the client disconnects; loads in the background, so the bot works text-only until it is ready (or if it fails) | `TtsService.prepare(text, lang)`, `.stream(sentences, lang) -> PCM16 chunks`; HTTP `POST /api/tts {text, lang}` -> streamed WAV | `src/tts/`, `frontend/src/app/tts-player.ts` |
| **Router** | One Apertus call sorts a turn into `answer`, `clarify`, `decline`, `emergency`, with probabilities and a fallback to `clarify` when unsure. Self-contained, configured by environment variables, model switch 8B / 70B by `ROUTER_MODEL` | Python `route(text, history) -> RouterResult`; stand-alone HTTP `POST /api/route` and demo page `GET /router` (`src/router/app.py`, port 8001) | `src/router/` ([router.md](../router.md)) |
| Certainty gate | Decides answer or no answer (CSS-33): five "not sure" conditions, fixed templates instead of a guess | `assess(Signals) -> Verdict`, `safe_reply(verdict, language)` | `src/certainty.py`, `src/safe_templates.py`, `src/prompts/answer_correctness.md` |
| Dialect detector | Tells whether a caller turn is written Swiss German (CSS-88): a region hint (`gsw`, `de-CH-VS`) or two or more Swiss German marker words; French, Italian and English never count. Picks the Swiss German fixed replies (CSS-92) and measures "dialect kept" in the answer eval (CSS-93) | `is_swiss_german(text, hint=None) -> bool`, `markers(text)` | `src/dialect.py` |
| Out-of-scope check | Keyword pre-check after the medical, personal data and recommendation checks (CSS-34): other topics get a fixed referral to customer service with a summary to take along (supplementary insurance, premiums and switching are answered since CSS-76, `ANSWERED_TOPICS`); `detect_english` marks English callers, who get everything in English since CSS-77 (AD17) | `check_out_of_scope(text) -> ScopeHit`, `out_of_scope_reply(hit, language)`, `detect_english(text)` | `src/out_of_scope.py` |
| Handover case facts | The facts on the summary card (CSS-163, G9): topic, Franchise and adult/child, bill, amount paid, split from the Python calculator; built in code from the turn, Standard German, checked by C-PII; nothing stored or logged | `case_facts(answer, text=, history=, profile=, calc=) -> list[str]` (in `handover.facts`) | `src/handover_summary.py` |
| Source list | Turns the source IDs an answer cites into title + link for the UI (CSS-37, G3); unknown IDs are dropped | `cite(ids) -> [{id, title, url, retrieved_at}]` | `src/sources.py` |
| Post-checks (L4) | Nineteen machine checks C-xx on every draft (C-ALLOW: output allowlist, `src/allowlist.py`, CSS-119); regenerate once, then fixed template (CSS-44) | `check_answer(answer, retrieved_sources, calculator_output, transcript)`, `answer_with_fallback(generate, ...)` | `src/guardrails.py`, eval `src/guardrail_eval.py` |
| Answer pipeline (Stage 2) | One text turn end to end: medical, personal data, recommendation and out-of-scope pre-checks, caller mood (`src/emotion.py`, G15, AD13), router, calculator inputs (8B, JSON), answer call (70B, top search pieces from `src/retrieval/`, full context as fallback, AD11; a short follow-up is searched with the previous caller turn, CSS-104; a follow-up that points back, such as "Wie alt muss ich für das sein?", is rewritten by the 8B into one standalone question for the router and the search, `src/follow_up.py`, CSS-150, AD23), certainty gate, post-checks | `respond(text, language, history, profile=) -> {answer, calculator_output, ...}`, HTTP `POST /api/answer {text, lang, history, profile}` (history: last 5 exchanges from the browser, AD8; profile: context bar, AD14, `src/profile.py`) | `src/answer.py`, `src/prompts/answer.md`, `src/api/main.py` |
| Answer streaming (CSS-62) | Passes the first 70B draft on while it is written: reads `answer_text` out of the unfinished JSON and releases whole sentences that pass the sentence checks (C-REC, C-MED, C-BIND, C-PII, C-HAND, C-LANG, C-NUM); the fully checked answer replaces the streamed text (AD20) | `respond(..., on_text=, stream=)`, `Llm.stream_call`, HTTP `POST /api/answer/stream` -> events `text`, `final`, `error` | `src/answer_stream.py`, `src/answer.py`, `src/api/main.py` |
| Synthetic PDF reader (CSS-57) | Synthetic header check ("SYNTHETISCHES BEISPIEL", "KEIN ECHTES DOKUMENT") and expected layout, text extraction, labelled numeric fields and reconciliation of statement totals; no PDF persistence | `read_sample_bill(bytes) -> SampleBill`; `POST /api/bill/answer` JSON (base64 PDF, question, language) | `src/sample_bill.py`, `src/calculator.py`, `src/api/main.py` |
| Chart data | Picks the chart for a checked answer from its route (CSS-82, AD18): `split` from the calculator result for a calculated bill, `curve` (law parameters, the caller's own Franchise or the marked ordinary one) for an explain question about Franchise / Selbstbehalt; otherwise `null`. Apertus never writes chart numbers | `chart_for(answer, calc, calc_args, text, deductible, is_child)`, answer JSON field `chart` | `src/chart.py`; drawn by the widget: `split` as a stacked bar (`frontend/src/app/chart-split.ts`, CSS-83; Spitalbeitrag block and sliders for bill and hospital days, CSS-87, hospital days by rule in `src/hospital.py`) |
| Pipeline live view (demo) | Shows every answer turn live while the real app runs: guardrails, router label and confidence, calculator, sources, streamed 70B text, post-checks, seconds per step. Off unless `PIPELINE_TRACE=1`; in-memory events only, dropped when no page listens (AD25) | `trace.emit(kind, ...)` in `respond()`; `GET /api/trace` (server-sent events), page `GET /pipeline` | `src/trace.py`, `src/api/static/pipeline.html`, [pipeline-live.md](../pipeline-live.md) |

## 5.2 Level 2

The one block that needs a second level is the answer pipeline. Its parts and their order are
in [overview §2 and §3](overview.md#2-building-blocks) and in [flow.md](../flow.md); the rules each part
enforces are in [guardrails.md](../guardrails.md). The code is `src/answer.py` (`respond()`), which calls
the pre-checks (`src/router/medical.py`, `src/stt/personal_data.py`, `src/injection.py`, `src/noise.py`,
`src/out_of_scope.py`), the mood reader (`src/emotion.py`), the router (`src/router/`), the calculator
(`src/calculator.py`, `src/hospital.py`), the search (`src/retrieval/`), the post-checks
(`src/guardrails.py`, `src/allowlist.py`) and the certainty gate (`src/certainty.py`).

---

[← 4. Solution Strategy](04-solution-strategy.md) · [Overview](README.md) · [6. Runtime View →](06-runtime-view.md)
