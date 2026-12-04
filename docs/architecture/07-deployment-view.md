# 7. Deployment View

> The runtime infrastructure and what runs where. This section carries the
> mandatory target-architecture statement from the technical report, so make it
> concrete: nodes, processes, and what crosses a network boundary.

## 7.1 Target architecture (mandatory)

> State which of the three the project is deployable in, and argue it:
>
> - **a) On-premise** — on the organisation's own infrastructure and
>   administration.
> - **b) Air-gapped** — no external network connection at runtime.
> - **c) Sovereign Swiss cloud** — operated in Switzerland, under Swiss
>   jurisdiction, with Swiss data residency.

**TODO** — chosen target: `a | b | c`, because `...`

## 7.2 Infrastructure

> *Diagram:* add the deployment view as `../diagrams/07-deployment.png` and
> embed it here with `![Deployment view](../diagrams/07-deployment.png)`.

| Node | Runs | Requirements | Notes |
| --- | --- | --- | --- |
| Backend container (`Dockerfile`) | FastAPI (`src/api`), STT (`src/stt`, faster-whisper) | CPU: ~2 GB RAM for STT, ~3.5 GB disk for weights; optional NVIDIA GPU (float16) | Weights baked into the image, `HF_HUB_OFFLINE=1` |
| Dev Mac (Apple Silicon) | Same app, STT via mlx-whisper (8-bit) | ~2 GB RAM, Metal GPU | `uv run uvicorn src.api.main:app` |
| **TODO** | | GPU / RAM / disk | |

## 7.3 Dependencies: build time vs. runtime

> Separate these explicitly — it is what makes the air-gapped claim checkable.
> Anything that must be reachable at runtime is a constraint on deployment;
> anything needed only to build can be vendored beforehand.

| Dependency | Build time | Runtime | Self-hostable | Licence |
| --- | --- | --- | --- | --- |
| Apertus v1.5 weights / endpoint | | ✅ | ✅ | **TODO** |
| ASR model `gcoli/whisper-large-v3-swiss-german-mit` (CTranslate2 copy in `ct2/`, MLX 8-bit build on Mac) | ✅ download from Hugging Face during `docker build` | ✅ read from local disk only | ✅ | MIT |
| ffmpeg (audio decoding) | ✅ apt package | ✅ local binary | ✅ | LGPL/GPL |
| Source corpus / index | | | | **TODO** |
| **TODO** | | | | |

---

[← 6. Runtime View](06-runtime-view.md) · [Overview](README.md) · [8. Cross-cutting Concepts →](08-crosscutting-concepts.md)
