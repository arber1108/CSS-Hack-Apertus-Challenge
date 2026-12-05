# Input flow: from spoken question to answer

How one customer turn is processed at runtime. This is the proposed target flow; the long form
is arc42 [§6 Runtime view](architecture/06-runtime-view.md), the decisions are
[AD4](architecture/09-architecture-decisions.md). Which parts are must-haves and which extras:
[scope.md](scope.md).

Source of the diagram: [diagrams/06-runtime-flow.mmd](diagrams/06-runtime-flow.mmd) (Mermaid).

**Design principle:** the bot almost never hands over to a CSS advisor. It answers, asks a
clarifying question, or says plainly that it has no reliable answer and points to official
information. Only a medical emergency leads to people (CSS medical advice line, doctor, 144).
A customer may say personal data, but the bot does not use, repeat or store it (G6, AD10): it
declines and points to customer service.

```mermaid
flowchart TD
    U([🎙 Customer speaks]) --> STT[Whisper Swiss German<br/>transcript + dialect detection]
    STT --> IG{Input guardrail<br/>medical emergency?<br/>deterministic rules}
    IG -- emergency / medical --> MED[Pointer: CSS 24h medical advice,<br/>doctor, 144 · no advice]
    IG -- ok --> R{Apertus 8B router<br/>constrained choice: answer · clarify · decline · emergency<br/>temp 0, few-shot, confidence from first-token logprob}

    R -- clarify --> CQ[Apertus: phrase the clarifying question]
    R -- low or close confidence --> CQ
    R -- emergency --> MED
    R -- answer / decline --> RAG[RAG: find sources<br/>BAG / CSS, DE/FR/IT]

    RAG -- no source --> UNS[Say: no reliable answer<br/>clarifying question or pointer to official info]
    RAG --> CALC{Calculation needed?}
    CALC -- yes --> RC[Calculator<br/>deductible / co-payment / max 700]
    CALC -- no --> AP
    RC --> AP[Apertus: answer in the caller's dialect<br/>only from sources + calculated values<br/>decline = factors + next step]

    AP --> OG{Output check<br/>source cited? numbers = calculator?<br/>no recommendation?}
    OG -- fail, first time --> AP
    OG -- fail again --> UNC[Answer with explicit uncertainty<br/>+ pointer to official info]
    OG -- ok --> OUT([💬 Answer with sources<br/>+ calculation steps])
    CQ --> OUT
    UNS --> OUT
    UNC --> OUT
    MED --> OUT
    OUT -. follow-up question + conversation memory .-> STT
```

## Steps

Hybrid search for step 4 is built in `src/retrieval/` (CSS-50) and wired into `src/answer.py` (CSS-51; on by default since the A/B after the
new BAG pages, 71/80 against 63/80 for the full context, `docs/eval.md`; `RETRIEVAL=off` is the escape hatch). On: the top 5 pieces in the caller's
language (German if there are none) plus the always-sources (law, sample bills) and the main page of the caller's language (`_CORE`) go into the prompt; short pages with a hit (up to 3000 characters) go in whole; `off`, or if
the index is missing or finds nothing: the full context as before. Caller text is only a query, never indexed (CSS-52). Pages are split into sections that keep source id, title,
language and URL; BM25 (keyword, German first via `analyzers.py`) and bge-m3 (embeddings) rank them
separately and reciprocal rank fusion merges the two lists. Build: `uv run --group search python -m src.retrieval build`;
try: `uv run --group search python -m src.retrieval search "Fraanchise höchi"`.

Implemented for text input in `src/answer.py` (`respond()`, HTTP `POST /api/answer`): steps 1 to 7,
with the hybrid search above as step 4 (arc42 AD11). Calculator inputs come from
one 8B JSON call; an input the caller did not say is rejected and leads to a clarifying question.


1. **Speech to text.** Whisper (Swiss German) returns the transcript and the detected dialect
   ([AD3](architecture/09-architecture-decisions.md)).
2. **Input checks (rules, no model).** In `src/answer.py` (`respond()`), in this order: keywords for a
   medical emergency or a medical question lead to a pointer (CSS 24h medical advice, doctor, 144) and
   no advice; personal data, a request for staff data or a wish for a human lead to the referral to
   customer service; rule attacks (`src/injection.py`) and noise ("test, test") get a fixed reply;
   other topics (`src/out_of_scope.py`) are referred to customer service. Everything else passes. The
   caller's mood (`src/emotion.py`, G15) is read here and only changes the tone.
3. **Router (Apertus 8B, one call).** Sorts the turn into `answer`, `clarify`, `decline`,
   `emergency` (safety net behind the rule in step 2) or `smalltalk` (CSS-156). The call uses constrained output with the
   five labels as the only allowed values, temperature 0 and a few examples in the prompt (see
   "Router call" below). If the confidence is low or two labels are close, the turn is treated as
   `clarify`, so the bot asks instead of guessing.
   `smalltalk` ends the turn here: Apertus 8B writes one short sentence in the caller's language, the
   code checks it (no digit, number word, amount, topic, medical or technical word, at most two
   sentences and 200 characters, right language) and appends a fixed hint; anything else, an empty
   reply or a timeout (`SMALLTALK_TIMEOUT_S`, default 5 s) gives the fixed `smalltalk` text
   (`src/smalltalk.py`, CSS-157). No search, calculator, 70B, fact check, sources or chart.
4. **Retrieval.** For `answer` and `decline`, find passages in `src/knowledge/`. If no source is
   found, the bot says it has no reliable answer and asks a clarifying question or points to
   official information. It never answers without a source.
5. **Calculator.** If the question needs amounts, the Python calculator computes deductible,
   co-payment and the CHF 700 cap. The model never calculates.
6. **Apertus answers**, in the caller's dialect, only from the retrieved sources and the
   calculated values. For `decline` (e.g. "which deductible?") it gives the factors and a next
   step, not a recommendation.
7. **Output check (rules, no model).** The answer must cite a source, its numbers must equal the
   calculator's values, and it must contain no recommendation. On failure Apertus regenerates once.
   If the second answer fails too, the bot answers with explicit uncertainty and points to
   official information.

   **Streaming (CSS-62, arc42 AD20).** The widget asks `POST /api/answer/stream`. While Apertus
   writes the first draft, every complete sentence that passes the sentence checks (C-REC, C-MED,
   C-BIND, C-PII, C-HAND, C-LANG, C-NUM) is sent as a `text` event; the first failing sentence stops
   the stream. The full checks of this step (also C-SRC, C-LEN, C-ASM) run on the finished draft,
   and the checked answer is sent as `final`, which always replaces the streamed text. If the draft
   is written again, a `reset` event comes first (the widget clears the text and shows "Ich prüfe die
   Antwort nochmals …", CSS-98); the second draft is not streamed. Fixed replies send only `final`.
8. **Reply** with sources and the calculation steps. A follow-up question re-enters at step 1,
   with conversation memory (extra E3). A follow-up that points back ("das", "dafür", "Und bei Kindern?")
   is first rewritten by Apertus 8B into one standalone question; the router and the search read that,
   the answer gets it as a hint next to the caller's own words (`src/follow_up.py`, CSS-150, arc42 AD23).

   **Chart (CSS-82, CSS-86, arc42 AD18).** After the output check the code adds `chart` to the reply
   (`src/chart.py`): a `split` bar for a calculated bill (with a year bar when earlier bills were named,
   CSS-87), an explainer `curve` for "how do Franchise and Selbstbehalt work", and on `explain` also a
   maternity timeline, age-group curves or a year bar «how much at most» (CSS-87); `null` for every other route. The backend calculator supplies the numbers, the
   code picks the chart type from the route of the checked answer, and the widget only draws. Apertus
   writes no chart code and no chart numbers, so it cannot invent a value: a `chart` in its JSON is
   overwritten. Schema: `docs/stage-2-answer-and-speech.md` §6.1; tests `tests/test_chart.py`.

## Why this shape

- **Hard rules first, but only where a model must not decide:** medical emergencies.
- **Router once, up front, with the small Apertus.** Faster than a second model call after the
  answer, stays within the runtime rule (only Apertus), and the 70B does the actual work. A low or
  close confidence leads to a question, which fits "show uncertainty, don't guess" (M7).
- **No source, no answer.** An honest "I have no reliable answer" instead of hallucination (hard
  rule 6), with a way forward instead of a dead end.
- **Numbers only from the calculator**, and the output check compares them with Apertus' text.
- **Deterministic output check instead of a second model call.** It can be unit-tested and is easy
  to explain in the report. One regeneration gives a failed answer a second chance before the bot
  falls back to stating its uncertainty.

## Open points

- **Test case 10 and personal data (resolved 4 Dec, CSS-20, CSS-30).** Personal data leads to
  `handover` set in code: the bot says it has no access to personal statements, does not repeat the
  number and names customer service and myCSS; it transfers nothing to staff. Nothing is stored
  ([AD10](architecture/09-architecture-decisions.md)). This matches case 10, hard rule 4 and G6.
- **Router model.** Laya was considered but is not allowed at runtime, so the router is Apertus 8B
  ([AD4](architecture/09-architecture-decisions.md)). Laya stays a recommendation for the customer in
  the pitch.
- The pointer in emergencies comes from `src/knowledge/css-kontakt-medizinischer-rat.md`; check
  the numbers against the official CSS page.
- Latency of the router call and of one regeneration is measured in [eval.md](eval.md) (demo latency
  baseline, CSS-100; time to first word with streaming, CSS-97).

## Router call (tested on the gateway, 4 Dec 2026)

Implemented in `src/router/`; usage and integration in [router.md](router.md).

The Keera Gateway runs vLLM 0.23. `apertus-v1-5-8b` accepts constrained output and returns logprobs:

```json
{
  "model": "apertus-v1-5-8b",
  "temperature": 0,
  "max_tokens": 5,
  "structured_outputs": {"choice": ["answer", "clarify", "decline", "emergency"]},
  "logprobs": true,
  "top_logprobs": 5
}
```

- **The parameter is `structured_outputs` with `choice`.** `guided_choice` is ignored on this vLLM
  version.
- **Labels are split into several tokens** (for example `clar` + `ify`), so the confidence is the
  logprob of the **first token**, compared across the first tokens of the four labels. Example:
  `clar` at -0.0015 against `dec` at -12.0 is a clear `clarify`.
- **Zero-shot is not enough.** With only an instruction in the system prompt, "Welche Franchise söll
  ich näh?" came back as `clarify`, but `decline` is expected. The prompt needs few-shot examples
  per label, including dialect phrasings; measure router accuracy on the 10 test cases and extra
  dialect questions in [eval.md](eval.md).
