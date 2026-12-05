# 6. Runtime View

> Walk through the scenarios that matter, as sequences. The four below are the
> ones the challenge evaluates, so cover at least these; add any scenario where
> the architecture is non-obvious. Sequence diagrams go in `../diagrams/`.

## 6.0 Overview: one customer turn

Target flow for every turn, with the guardrails, the router, retrieval, calculator and output
check. Detail and rationale: [flow.md](../flow.md). Full pipeline with every exit and the voice
sequence: [overview §3 and §4](overview.md#3-one-turn-from-question-to-checked-answer). Diagram source:
[../diagrams/06-runtime-flow.mmd](../diagrams/06-runtime-flow.mmd).

```mermaid
flowchart LR
    A[Whisper] --> B{Input guardrails}
    B --> C{Apertus 8B router}
    C --> D[RAG + calculator]
    D --> E[Apertus]
    E --> F{Output check}
    F --> G([Answer with sources])
    G -. widget, unless muted .-> T([Qwen3-TTS reads it aloud])
    B -. medical emergency .-> H([Pointer: medical advice / 144])
    C -. clarify .-> Q([Clarifying question])
    C -. emergency .-> H
    D -. no source .-> U([No reliable answer + pointer])
    F -. fails twice .-> U
```

The scenarios below are paths through this flow: 6.1 is the `answer` path, 6.2 the `decline` path,
6.3 the `clarify` path, 6.4 the paths without a reliable answer (rare; handover to people only in
medical emergencies).

**Tone (G15, CSS-65, AD13).** Right after the input guardrails, `src/emotion.py` reads the turn and the
caller's earlier turns (no model call) and returns `neutral`, `confused`, `frustrated` or
`distressed`. The state does not change the route. It adds a brief to the answer call (simpler or
shorter) and, after the output check, one fixed acknowledgement sentence; from the second
frustrated turn in a row, or when distressed, also the contact sentence and the summary box. A bare
"Das verstehe ich nicht." right after a bot answer skips the router and re-explains that answer.
Medical, personal-data and injection replies are left untouched. The state is never logged (AD10).

**Einfacher erklären (CSS-81, AD19).** Under an `explain` or `calculate` answer with sources the
widget shows a third small button. A tap sends the same question again with `style: "simple"` and the
history from before that question; the whole flow above runs unchanged, only the answer call gets a
fixed plain-language brief. The reply appears as a new bot message below the first answer, marked
"Einfacher erklärt", with its own "Anhören" and "Quellen" and no further "Einfacher erklären". The
question is not repeated in the chat. The button is used once per answer; after an error it can be
tried again.

## 6.0.1 Spoken answer (CSS-70)

After the text answer is on screen, the widget sends the same checked `answer_text` and the answer
`language` to `POST /api/tts`. The server normalises it (amounts, percentages, dates and phone numbers
as words; no links), splits it into sentences and synthesises them one after the other on its TTS
worker thread. The WAV streams back as it is made and the widget plays the chunks with Web Audio, so
the first sentence starts after about 0.3 s on the Mac while the rest is still generated. A new
question, the microphone, "new chat" or the "Stopp" button under the answer stop playback at once and cancel the
request; the server then stops generating. Nothing is stored or logged. If TTS is off, still loading
or fails, `/api/tts` answers 503 and the widget stays silent: the text answer is unaffected.

**Barge-in while the bot speaks (CSS-64).** The user presses the microphone while an answer is read
aloud. In the same click, before the browser asks for the microphone, the widget silences all
scheduled audio and aborts the `/api/tts` request, also when it is still waiting for the first
chunk. On the server, Starlette sees the disconnect and cancels the stream; the wait for the next
chunk is abandoned instead of awaited, so the synthesis is cancelled at once and the TTS worker
stops after the chunk it is making. The next question does not queue behind the old answer. The
conversation is untouched: the answer text stays on screen and goes out as history with the next
turn (last 5 exchanges, CSS-27), so the bot still knows what it said. While a text answer is still
being made, the input is locked; interrupting that step is not built yet.

## 6.1 Sourced answer to a spoken question about the sample bill

> Happy path, end to end: audio in → transcript → retrieval → answer with
> sources → text out. Name the component at each step and say where the
> Franchise / Selbstbehalt figures are computed.

**TODO**

### Synthetic PDF path (CSS-57)

The caller selects one of the two synthetic PDFs and asks a question, or
uses the default question to explain and recalculate it. The widget sends bounded
JSON to `/api/bill/answer`. The server checks the synthetic header and expected
layout, extracts text with `pypdf` in memory and reads only labelled totals. The
calculator converts the annual totals after this bill to the balances before it,
recalculates the split and checks the printed totals. Apertus routes the safe
numeric question and writes the answer from the calculator result, law source and
numeric sample source. The usual output checks and source display apply. An unknown
PDF is rejected before parsing or any model call; no PDF text or question is logged.

## 6.2 Recommendation request — "Which deductible should I choose?"

> How the system recognises the request as out of scope and still returns
> something useful: the relevant factors and a next step, without a personal
> recommendation. Say which component makes that call.

**TODO**

## 6.3 Ambiguous request — clarifying question

> What counts as ambiguous, how that is detected, and how the clarification is
> fed back into the next turn.

**TODO**

## 6.4 Out-of-scope or unanswerable question — handover

> How "I cannot answer this reliably" is reached rather than guessed past, and
> what the handover to an advisor carries with it.

**TODO**

---

[← 5. Building Block View](05-building-block-view.md) · [Overview](README.md) · [7. Deployment View →](07-deployment-view.md)
