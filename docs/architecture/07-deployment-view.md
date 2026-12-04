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
| Application host (developer laptop, or one container) | Backend, ASR, calculator, knowledge base | **TODO** | Gets its configuration from `.env`; see [§8.7](08-crosscutting-concepts.md#87-configuration) |
| Keera Gateway (`gateway.keera.ch`) | OpenAI-compatible API in front of the model | Outbound HTTPS from the application host | Shared by about 150 hackathon participants |
| CSCS | Apertus v1.5, 8B and 70B | None on our side | Operated by CSCS; we have no access beyond the API |
| Backend container (`Dockerfile`) | FastAPI (`src/api`), STT (`src/stt`, faster-whisper) | CPU: ~2 GB RAM for STT, ~3.5 GB disk for weights; optional NVIDIA GPU (float16) | Weights baked into the image, `HF_HUB_OFFLINE=1` |
| Dev Mac (Apple Silicon) | Same app, STT via mlx-whisper (8-bit) | ~2 GB RAM, Metal GPU | `uv run uvicorn src.api.main:app` |
| **TODO** | | GPU / RAM / disk | |

**Where Apertus runs now.** During the hackathon the model runs at CSCS and we
reach it through the Keera Gateway. It is the only call that leaves the
application host. Setup from a fresh clone: [setup-inference.md](../setup-inference.md).

**Swapping the endpoint.** The application knows the model only as an
OpenAI-compatible endpoint, given by `LLM_BASE_URL`, `LLM_API_KEY` and
`LLM_NAME`. Moving to a self-hosted target means changing these values and no
code. Apertus v1.5 can be served with vLLM through the swiss-ai image
`ghcr.io/swiss-ai/vllm_apertus_1.5_release`, which exposes the same API (see
[resources.md](../resources.md#apertus-models)). We have not run this ourselves
yet, and the GPU requirements for 70B are still **TODO**.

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

## 7.4 Continuous integration

One GitHub Actions job, `test` (`.github/workflows/ci.yml`), runs `uv sync --frozen` and
`uv run pytest` on `ubuntu-latest` with Python 3.12, on every push to `main` and on every pull
request. It installs ffmpeg from apt, as the `Dockerfile` does. It needs no secrets and calls no network service: tests that run the real STT model
(marker `model`) are skipped, and no test calls Apertus. There is no deploy job and only one
environment. Hardening: read-only `contents` permission, actions pinned to commit SHAs,
no persisted checkout credentials, `pull_request` (never `pull_request_target`), 10-minute
timeout. A new push to a pull request cancels its older run; runs on `main` are never cancelled.

---

[← 6. Runtime View](06-runtime-view.md) · [Overview](README.md) · [8. Cross-cutting Concepts →](08-crosscutting-concepts.md)
