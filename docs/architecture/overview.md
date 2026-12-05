# Architecture at a glance

Six diagrams, one page. Detail and reasons live in the arc42 sections linked under each one.

## 1. Context: who talks to what

```mermaid
flowchart LR
    caller(["Caller<br/>speaks or types<br/>DE / CH-DE / FR / IT"])

    subgraph host["Our machine: Mac demo or container"]
        widget["Chat widget<br/>&lt;css-voicebot&gt;<br/>(browser)"]
        api["Voicebot backend<br/>FastAPI"]
        local["Local models<br/>Whisper STT · Qwen3-TTS · bge-m3"]
        kb[("Knowledge base<br/>src/knowledge/<br/>official sources")]
    end

    subgraph swiss["Switzerland"]
        gw["Keera Gateway"] --> cscs["Apertus v1.5<br/>8B + 70B at CSCS"]
    end

    advisor(["CSS customer service<br/>0844 277 277"])
    med(["Medical line / 144"])

    caller <--> widget
    widget <--> api
    api --- local
    api --- kb
    api <-->|"prompt only:<br/>question + sources"| gw
    widget -. "contact + summary<br/>to take along" .-> advisor
    widget -. "emergency pointer" .-> med
```

The only call that leaves our machine is the prompt to Apertus. No personal data in it.
More: [§3 Context and Scope](03-context-and-scope.md).

## 2. Building blocks

```mermaid
flowchart TB
    subgraph fe["frontend/ (Angular Web Component)"]
        w["Widget<br/>mic · text · answer cards · context bar"]
        tp["TTS player<br/>Web Audio, barge-in"]
    end

    subgraph be["src/ (Python, FastAPI)"]
        api["api/main.py<br/>/api/stt · /api/answer (+ /stream) · /api/tts · /api/bill/answer"]
        stt["stt/<br/>Whisper Swiss German"]
        ans["answer.py<br/>answer pipeline"]
        tts["tts/<br/>Qwen3-TTS"]

        subgraph pipe["used by the answer pipeline"]
            pre["Pre-checks<br/>medical · personal data · scope"]
            emo["emotion.py<br/>caller mood"]
            rt["router/<br/>Apertus 8B"]
            calc["calculator.py<br/>all arithmetic"]
            ret["retrieval/<br/>BM25 + bge-m3"]
            gr["guardrails.py<br/>17 post-checks"]
            cert["certainty.py<br/>safe templates"]
        end
    end

    w -- audio --> api
    w -- text + last 5 exchanges --> api
    tp -- answer text --> api
    api --> stt
    api --> ans
    api --> tts
    ans --> pre & emo & rt & calc & ret & gr & cert
```

More: [§5 Building Block View](05-building-block-view.md).

## 3. One turn: from question to checked answer

```mermaid
flowchart TD
    q(["Question as text<br/>(typed or from STT)"]) --> pre{"Pre-checks<br/>rules, no model"}

    pre -- "medical" --> MED(["Medical line / 144<br/>no advice"])
    pre -- "personal data" --> PD(["Not accepted<br/>→ customer service"])
    pre -- "wants a human" --> HO(["Contact + summary"])
    pre -- "other topic" --> OOS(["Customer service<br/>+ summary"])
    pre -- "rule attack or noise" --> INJ(["Fixed reply<br/>no model call"])
    pre -- "ok" --> mood["Caller mood<br/>neutral · confused · frustrated · distressed"]

    mood --> R{"Router<br/>Apertus 8B"}
    R -- "unsure / clarify" --> CQ(["Clarifying question<br/>+ quick replies"])
    R -- "emergency" --> MED
    R -- "decline<br/>(recommendation asked)" --> SRC
    R -- "answer" --> CI["Calculator inputs<br/>Apertus 8B → JSON"]

    CI -- "amount missing" --> CQ
    CI -- "inputs ok" --> CALC["Python calculator<br/>Franchise · 10 % · cap 700"]
    CI -- "no calculation" --> SRC
    CALC --> SRC["Sources<br/>top pieces (retrieval, default),<br/>full context if RETRIEVAL=off"]

    SRC --> GEN["Apertus 70B<br/>writes the answer (streamed sentence by sentence)<br/>only from sources + calculator values"]
    GEN --> CHK{"Post-checks C-xx<br/>source? numbers = calculator?<br/>no recommendation? length?"}
    CHK -- "fail, 1st time" --> GEN
    CHK -- "fail, 2nd time" --> UNS(["No reliable answer<br/>+ contact"])
    CHK -- "ok" --> OUT(["Answer + sources<br/>+ calculation steps<br/>+ chart data"])
```

Every path ends in a fixed text or a checked answer; the model never answers unchecked.
Mood only changes the tone (shorter, simpler, one empathy sentence), never the route.
More: [§6 Runtime View](06-runtime-view.md), [flow.md](../flow.md), [guardrails.md](../guardrails.md).

## 4. Voice turn in time

```mermaid
sequenceDiagram
    actor C as Caller
    participant W as Widget (browser)
    participant B as Backend
    participant A as Apertus (Keera / CSCS)

    C->>W: speaks
    W->>B: POST /api/stt (audio)
    B-->>W: transcript, language, amounts
    W->>B: POST /api/answer/stream (text, last 5 exchanges, context bar)
    B->>A: router 8B, calculator inputs 8B
    B->>A: answer 70B
    B-->>W: sentences while the 70B writes, then the checked answer + sources
    W->>B: POST /api/tts (answer text)
    B-->>W: WAV stream, sentence by sentence
    W-->>C: shows text, reads it aloud
    C->>W: presses mic while bot speaks
    W->>W: stop audio at once
    W-xB: cancel TTS request
```

More: [§6.0.1 Spoken answer](06-runtime-view.md#601-spoken-answer-css-70).

## 5. Deployment

```mermaid
flowchart LR
    subgraph mac["Demo: Mac, Apple Silicon"]
        m1["uvicorn src.api.main:app"]
        m2["mlx-whisper 8-bit<br/>mlx-audio Qwen3-TTS"]
    end

    subgraph ctr["Container image (ghcr.io, CI on main)"]
        c1["uvicorn, non-root"]
        c2["faster-whisper int8<br/>Qwen3-TTS PyTorch CPU<br/>weights baked in, offline"]
    end

    gw["Keera Gateway<br/>OpenAI-compatible API"] --> cscs["CSCS<br/>Apertus 8B + 70B"]

    mac -- HTTPS --> gw
    ctr -- HTTPS --> gw
    ctr -. "later: same API, self-hosted vLLM<br/>= change LLM_BASE_URL, no code" .-> vllm["own Apertus<br/>(on-prem / Swiss cloud)"]
```

More: [§7 Deployment View](07-deployment-view.md).

## 6. Data and privacy

```mermaid
flowchart LR
    subgraph browser["Browser (caller's device)"]
        hist[("Chat history<br/>+ summary to take along")]
    end

    subgraph server["Backend: keeps nothing"]
        mem["Audio + transcript<br/>in memory only"]
        log[("Log per turn:<br/>route · checks · source IDs · latency")]
    end

    ap["Apertus<br/>(Switzerland)"]

    hist -- "question + last 5 exchanges" --> mem
    mem -- "answer" --> hist
    mem -- "prompt" --> ap
    mem -- "no text, no amounts, no names" --> log
```

Personal data is detected before Apertus and refused; the mood state is never logged.
More: [§8.4 Data protection](08-crosscutting-concepts.md#84-data-protection-and-privacy), AD10.

---

[Overview](README.md)
