# 5. Building Block View

## 5.1 Whitebox: overall system

> The top-level decomposition — the boxes inside the boundary drawn in §3 and
> what each is responsible for. Keep this to one level; nest deeper levels
> below only where a block is genuinely complex.

Components, models and calls (orange, dashed = planned RAG with bge-m3). Source:
[../diagrams/05-architecture.mmd](../diagrams/05-architecture.mmd).

```mermaid
flowchart LR
    %% Components and models. Dashed / orange = planned.
    subgraph Client["Browser / myCSS"]
        W["Chat widget css-voicebot<br/>Angular Element, frontend/<br/>mic, upload, text, DE/FR/IT"]
    end

    subgraph Backend["Backend: FastAPI, one container (src/api)"]
        direction TB
        STTS["STT service src/stt<br/>faster-whisper / MLX<br/>amounts + personal-data flag"]
        PIPE["Answer pipeline src/answer.py<br/>respond()"]
        PRE["Rule pre-checks<br/>medical, personal data, injection,<br/>recommendation, out of scope"]
        RT["Router src/router<br/>rules + Apertus 8B"]
        CALC["Calculator src/calculator.py"]
        KB[("Knowledge base src/knowledge<br/>BAG, CSS, KVG/KVV DE/FR/IT<br/>URL + retrieval date")]
        GUARD["Certainty gate + post-checks<br/>src/certainty.py, src/guardrails.py<br/>fixed templates src/safe_templates.py"]
        SRCL["Source list src/sources.py"]
        PIPE --> PRE --> RT
        PIPE --> CALC
        PIPE --> KB
        PIPE --> GUARD --> SRCL
    end

    subgraph Open["Open-weights models, runtime"]
        WH["Whisper large-v3<br/>Swiss German fine-tune, MIT<br/>runs in the container"]
        EMB["bge-m3 embeddings<br/>PLANNED, CSS-48 to 53"]
    end

    subgraph CSCS["Apertus v1.5 at CSCS via Keera Gateway"]
        A8["Apertus 8B<br/>router, calculator inputs"]
        A70["Apertus 70B<br/>answer in the caller's dialect"]
    end

    W -- "POST /api/stt audio" --> STTS
    STTS --> WH
    STTS -- "transcript, dialect" --> W
    W -- "POST /api/answer text, lang, last 5 exchanges" --> PIPE
    RT --> A8
    PIPE -- "calculator inputs" --> A8
    PIPE -- "answer call: sources + calc values" --> A70
    PIPE -- "answer, sources, calculation" --> W

    LOG["Logs: route, check results, latency only<br/>no transcript, no conversation (AD10)"]:::note
    PIPE -.-> LOG
    KB -. "planned: index + vector search" .-> EMB
    ELD["ElevenLabs: only for synthetic test audio, never at runtime"]:::note

    classDef planned stroke:#d97706,stroke-width:2px,stroke-dasharray:5 5,fill:#fff7ed,color:#7c2d12
    classDef note fill:#f3f4f6,stroke:#9ca3af,color:#374151
    class EMB planned
```

| Building block | Responsibility | Interfaces | Source |
| --- | --- | --- | --- |
| Chat widget `<css-voicebot>` | Chat UI: record or upload audio, type, show replies, DE / FR / IT | HTML custom element (`lang`, `api-base`, event `dismiss`); HTTP to the API | `frontend/` |
| HTTP API | Entry point for the widget; CORS; serves the widget at `/widget/` | `POST /api/stt`, `GET /health` | `src/api/` |
| Speech to text | Audio to the stage-1 JSON (transcript, amounts, personal-data flag) | `SttService.transcribe(bytes)` | `src/stt/` |
| **Router** | One Apertus call sorts a turn into `answer`, `clarify`, `decline`, `emergency`, with probabilities and a fallback to `clarify` when unsure. Self-contained, configured by environment variables, model switch 8B / 70B by `ROUTER_MODEL` | Python `route(text, history) -> RouterResult`; HTTP `POST /api/route` (for the Java backend); demo page `GET /router` | `src/router/` ([router.md](../router.md)) |
| Certainty gate | Decides answer or no answer (CSS-33): five "not sure" conditions, fixed templates instead of a guess | `assess(Signals) -> Verdict`, `safe_reply(verdict, language)` | `src/certainty.py`, `src/safe_templates.py`, `src/prompts/answer_correctness.md` |
| Out-of-scope check | Keyword pre-check after the medical, personal data and recommendation checks (CSS-34): other topics get a fixed referral to customer service with a summary to take along; English gets a German note with the number | `check_out_of_scope(text) -> ScopeHit`, `out_of_scope_reply(hit, language)`, `detect_english(text)`, `english_note()` | `src/out_of_scope.py` |
| Source list | Turns the source IDs an answer cites into title + link for the UI (CSS-37, G3); unknown IDs are dropped | `cite(ids) -> [{id, title, url, retrieved_at}]` | `src/sources.py` |
| Post-checks (L4) | Twelve machine checks C-xx on every draft; regenerate once, then fixed template (CSS-44) | `check_answer(answer, retrieved_sources, calculator_output, transcript)`, `answer_with_fallback(generate, ...)` | `src/guardrails.py`, eval `src/guardrail_eval.py` |
| Answer pipeline (Stage 2) | One text turn end to end: medical, personal data, recommendation and out-of-scope pre-checks, router, calculator inputs (8B, JSON), answer call (70B, whole knowledge base), certainty gate, post-checks | `respond(text, language, history) -> {answer, calculator_output, ...}`, HTTP `POST /api/answer {text, lang, history}` (history: last 5 exchanges from the browser, AD8) | `src/answer.py`, `src/prompts/answer.md`, `src/api/main.py` |
| **TODO** | | | `src/...` |

## 5.2 Level 2

> Decompose only the blocks that need it. For each: responsibility, interface,
> and anything a maintainer would otherwise have to read the code to learn.

**TODO**

---

[← 4. Solution Strategy](04-solution-strategy.md) · [Overview](README.md) · [6. Runtime View →](06-runtime-view.md)
