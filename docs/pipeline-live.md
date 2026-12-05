# Pipeline live view (`/pipeline`)

A page that shows each answer turn while it runs, next to the real app: input guardrails, follow-up
rewrite, router (label and confidence), calculator, hybrid search, Apertus 70B (streamed text),
post-checks and the answer, with seconds per step. Made for the pitch and for debugging. Decision: arc42 AD25.

## Start

```bash
# real backend + real Apertus (.env), view on the side
PIPELINE_TRACE=1 uv run --group search uvicorn src.api.main:app --port 8000
# Windows PowerShell: $env:PIPELINE_TRACE="1"; uv run --group search uvicorn src.api.main:app --port 8000
```

Then open http://localhost:8000/pipeline in one window and the widget (http://localhost:8000/widget/)
in another. Every question from the widget, from `/api/answer`, `/api/answer/stream` or `/api/bill/answer`
appears live. The box "Selbst fragen" on the page sends a question to `/api/answer/stream` as well.

Without a gateway (fake Apertus, real pipeline): `uv run python -m manual_tests.pipeline`.
Without any server: open the page and press "▶ Demo abspielen" (five scripted turns).

## What you see

| Node | Event from `respond()` | Shows |
|---|---|---|
| Guardrails | `input`, `input_ok` or `stop` (stage `input`) | which rule chip fired (Medizin, Personendaten, Mensch, Injection, Unsinn, Themenfremd, Empfehlung), language, mood |
| Follow-up | `step_start`/`step_end` 8B, `rewrite` | the standalone question (CSS-150), or "nicht nötig" |
| Router | `router`, `stop` (stage `router`) | label, confidence, input rule; fixed replies go to the lower lane |
| Rechner | `calculator` | the calculator amounts (CHF tiles) |
| Suche | `sources` | source ids and number of pieces |
| Apertus 70B | `draft`, `first_token`, `text`, `reset` | streamed text, a second draft after a failed check |
| Output-Check | `turn_end` | every check C-xx green or red, total time, first word |

Several turns at once queue up and play one after another (faster when more wait). A turn in
"Letzte Anfragen" can be played again.

## Privacy

Off by default: without `PIPELINE_TRACE=1`, `/pipeline` and `/api/trace` answer 404 and `trace.emit` does
nothing. With the flag on, nothing is stored or logged either, but an open page sees the caller text and the
answer text of every turn. Use it only for demos on your own machine, never in production (AD10, G6).
