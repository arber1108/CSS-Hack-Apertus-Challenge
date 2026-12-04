# 5. Building Block View

## 5.1 Whitebox: overall system

> The top-level decomposition — the boxes inside the boundary drawn in §3 and
> what each is responsible for. Keep this to one level; nest deeper levels
> below only where a block is genuinely complex.

> *Diagram:* add the overall building block view as
> `../diagrams/05-building-blocks.png` and embed it here with
> `![Building block view](../diagrams/05-building-blocks.png)`.

| Building block | Responsibility | Interfaces | Source |
| --- | --- | --- | --- |
| Chat widget `<css-voicebot>` | Chat UI: record or upload audio, type, show replies, DE / FR / IT | HTML custom element (`lang`, `api-base`, event `dismiss`); HTTP to the API | `frontend/` |
| HTTP API | Entry point for the widget; CORS; serves the widget at `/widget/` | `POST /api/stt`, `GET /health` | `src/api/` |
| Speech to text | Audio to the stage-1 JSON (transcript, amounts, personal-data flag) | `SttService.transcribe(bytes)` | `src/stt/` |
| **TODO** | | | `src/...` |

## 5.2 Level 2

> Decompose only the blocks that need it. For each: responsibility, interface,
> and anything a maintainer would otherwise have to read the code to learn.

**TODO**

---

[← 4. Solution Strategy](04-solution-strategy.md) · [Overview](README.md) · [6. Runtime View →](06-runtime-view.md)
