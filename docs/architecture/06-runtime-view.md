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

**CSS-169 edge cases.** Before routing or calculating, narrowly scoped input checks ask for the
missing context when the caller explicitly leaves the insurance branch, credited copayment,
bill label or treatment year unclear. A single amount in a follow-up fills the bill slot only
when the preceding bot turn asked for that bill. Explicit corrections and already credited
deductible amounts override an 8B extraction mistake; all arithmetic still runs in Python.
For matching year-switch and medicine questions, retrieval includes the relevant source page
and the 70B gets a short topic brief. These additions do not add an output check or replace
the free answer with a fixed answer path.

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

Cases 2 and 9 ("Franchise 300, Rechnung 1'000, was zahle ich?"): the widget records the audio and
sends it to `POST /api/stt`; Whisper returns the transcript. While the caller speaks, the widget sends
the audio so far every 2 s to `POST /api/stt/partial` with the widget language as a hint and shows the
text as «Vorläufig» (CSS-171, Chrome/Firefox webm only; off by default, `STT_PARTIAL=1` turns it on). That text is never sent on; a provisional request is skipped (409), not
queued, when the model is busy, so it delays a final transcription by one inference at most
(leave it off on a slow CPU). A pause of 2.2 s after at least 1 s of speech ends the
recording by itself (local level meter, `end-of-speech.ts`); «Fertig» and «Abbrechen» stay. A spoken amount or a confidence below
`STT_CONFIRM_CONFIDENCE` sets `needs_confirmation` (CSS-161): the widget shows the transcript and the
amounts and asks «Stimmt das?»; only after «Ja» (or a corrected text) does it go on (CSS-162). The text goes to `POST /api/answer/stream`
with the last 5 exchanges. The pre-checks pass, the router (Apertus 8B) says `answer`, and a second 8B
call extracts the inputs (Franchise 300, bill 1'000, nothing used yet) as JSON. **The Python calculator
computes the figures** (`src/calculator.py`): the insured pays 300 + 10 % × 700 = **CHF 370**, the
insurer 630, with steps and assumptions. The search passes the matching source pieces; the 70B writes the
answer only from them and the calculator result and cites `bag-kostenbeteiligung` and
`css-kostenbeteiligung`. The post-checks (C-NUM rejects any amount not from the calculator, a cited source
or the caller) run before the answer is final. The widget shows the text, the calculation table, the
sources and the chart, and reads it aloud (§6.0.1).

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

Case 7 ("Welche Franchise söll ich näh?"): a deterministic rule in the router
(`src/router/recommendation.py`) and the router label `decline` lead to a brief with a few neutral factors
from BAG / Priminfo (premium savings, how often one sees a doctor, money set aside for costs, at most four)
and a next step (the BAG Franchise calculator, CSS customer advice). The 70B writes it; C-REC blocks any
choice of a Franchise, model or insurer. A what-if calculation on request is allowed (it is not a
recommendation, G1).

## 6.3 Ambiguous request — clarifying question

Cases 4 and 8: either the router returns `clarify` (or is not confident enough and abstains), or the
router's input rules (`src/router/inputs.py`, G10) find a missing bill amount, an invalid or contradicting
Franchise. The bot then asks exactly one targeted question (C-CLAR), as fixed text with quick-reply chips
in the widget. The widget sends the last 5 exchanges with the next turn, so the answer to the question is
read together with the earlier amounts (a follow-up like "Und bei einer Rechnung von 3000?" reuses the
Franchise from before, CSS-149). Numbers that cannot be true (a Selbstbehalt above CHF 700, a negative bill)
get a kind fixed reply with the rule (CSS-108).
A router `clarify` without an input rule asks for the Franchise and what was already credited only when the turn
is about the caller's own costs (a bill, paying, "wie viel", a cost sharing word or a number, `asks_own_cost`);
a real question with no amounts in it (a question word or "?", at least five words, `is_open_question`) has nothing
to ask back and goes to the answer step, which answers with sources or hands over; only fragments and noise ("Und
jetz?", "Franchise.") are asked to rephrase. An age question ("Ab welchem Alter kann ich die Versicherung meiner
Eltern übernehmen?", `src/age_question.py`) is never asked back: it is answered with ZGB Art. 14, KVG Art. 64 and
the Franchise page, and the contract itself goes to the customer service (5 Dec, widget test).

## 6.4 Out-of-scope or unanswerable question — handover

Case 10 and the rare cases: code, not the model, sets `handover`. Personal data in the question (an
insurance number) or a request for data held by staff gets a fixed reply: the bot has no access to personal
statements, repeats nothing, names customer service (0844 277 277) and myCSS and shows a summary to
take along on screen (G9), with the case facts built in code (topic, Franchise, bill, calculator split;
`src/handover_summary.py`, CSS-163) and the buttons Kopieren and Drucken. It forwards nothing and stores nothing (AD10). The same happens for other topics
(`src/out_of_scope.py`) and when the certainty gate (`src/certainty.py`) is not sure: no source, router
unsure, calculator input missing, post-checks failing twice, or the model says `not_covered`. Medical
emergencies get the CSS medical line and 144 as options (for a child also the Kids Line), no advice (G2).

---

[← 5. Building Block View](05-building-block-view.md) · [Overview](README.md) · [7. Deployment View →](07-deployment-view.md)
