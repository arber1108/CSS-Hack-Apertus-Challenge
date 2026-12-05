# 3. Context and Scope

> Draw the boundary: what is inside the system, and every external party it
> talks to. Nothing about internals here — those start in section 5.

## 3.1 Business context

| Partner | Input to the system | Output from the system |
| --- | --- | --- |
| Customer | Spoken question; optionally the synthetic bill | Text answer with sources, a clarifying question, or a handover |
| Public source corpus (CSS public pages, BAG excerpts, authorities) | Reference content on Franchise, Selbstbehalt, models, premium reductions | — |
| Apertus inference endpoint (hosted by CSCS, reached through the Keera Gateway) | — | Understanding and generated answer text |
| Customer advisor | — | Handover with the question and what was already established |

Diagram: [overview §1 Context](overview.md#1-context-who-talks-to-what).

## 3.2 Technical context

| Interface | Channel / protocol | Payload | Notes |
| --- | --- | --- | --- |
| Customer → system | Browser microphone (`MediaRecorder`, webm/opus or mp4) or typed text in the widget; HTTP to `/api/stt`, `/api/answer` | Audio, text, last 5 exchanges, context bar | Audio at most 60 s (`STT_MAX_AUDIO_S`) and 10 MB (`STT_MAX_UPLOAD_MB`); text at most 2,000 characters |
| System → ASR | Local, in process (`src/stt/`) | Audio → transcript, language, amounts, personal-data flag | Swiss German Whisper; mlx-whisper on Apple Silicon, faster-whisper elsewhere (AD3) |
| System → Apertus | HTTPS, OpenAI-compatible API at `LLM_BASE_URL` (now `https://gateway.keera.ch/api/v1`) | Prompt → completion (chat completions, tool calls) | Auth via `LLM_API_KEY`, one key for the team. Models: see [AD1](09-architecture-decisions.md) |
| System → source index | Local, in process (`src/retrieval/`) | Caller text (as query only) → source pieces | Hybrid BM25 + bge-m3 over `src/knowledge/`, full context as fallback (AD11) |
| System → TTS *(optional, CSS-70)* | Local, in process: widget calls `POST /api/tts`, WAV streamed back, request aborted on barge-in (CSS-64) | Checked answer text → audio (Standard German, French, Italian) | Qwen3-TTS 0.6B CustomVoice, voice Serena, tempo 1.15; MLX on the Mac, PyTorch CPU in Docker; off with `TTS_ENABLED=0` (AD12) |

The Keera Gateway is the system's only external interface at runtime. Every
other row in this table is meant to stay on the machine that runs the system.
What crosses the boundary is the prompt: the transcribed question and the
retrieved source passages. No personal data is accepted, so none is sent
(OC1, OC2). Access setup: [setup-inference.md](../setup-inference.md).

## 3.3 Out of scope

> Say plainly what the prototype does not do. This is where unwarranted
> expectations get cut off — and the challenge explicitly asks for the
> prototype's limits to be visible.

- Choosing a deductible, insurer or plan for the user (R6, OC3)
- Medical, legal or individual insurance advice (R8)
- Any real customer, policy or health data (OC1, OC2)
- Login and identity (IAM Airlock, Kobil) and the Ionic hybrid app
- Closed models at runtime, including ElevenLabs as the bot's voice (TC1a)

Full scope with must-haves and extras: [scope.md](../scope.md#4-out-of-scope).

---

[← 2. Architecture Constraints](02-architecture-constraints.md) · [Overview](README.md) · [4. Solution Strategy →](04-solution-strategy.md)
