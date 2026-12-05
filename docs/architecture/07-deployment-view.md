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

**Chosen target: a) on-premise and b) air-gapped, and therefore also c) sovereign Swiss cloud.** The only external
call at runtime is the OpenAI-compatible endpoint `LLM_BASE_URL`; everything else (STT, TTS, search index,
calculator, knowledge base, widget) runs in one container with the weights baked in and `HF_HUB_OFFLINE=1`. For on-premise
or air-gapped operation Apertus is served with vLLM inside the organisation and only `LLM_BASE_URL` changes (§7.2). During
the hackathon the model runs at CSCS behind the Keera Gateway, which is Swiss infrastructure.

## 7.2 Infrastructure

Diagram: [overview §5 Deployment](overview.md#5-deployment).

| Node | Runs | Requirements | Notes |
| --- | --- | --- | --- |
| Application host (developer laptop, or one container) | Backend, ASR, TTS, search, calculator, knowledge base, widget | About 2 GB RAM for STT, 2.5 GB for TTS, bge-m3 (about 2.3 GB on disk); the Mac demo uses the Metal GPU, the container runs on CPU | Gets its configuration from `.env`; see [§8.7](08-crosscutting-concepts.md#87-configuration) |
| Keera Gateway (`gateway.keera.ch`) | OpenAI-compatible API in front of the model | Outbound HTTPS from the application host | Shared by about 150 hackathon participants |
| CSCS | Apertus v1.5, 8B and 70B | None on our side | Operated by CSCS; we have no access beyond the API |
| Backend container (`Dockerfile`, `compose.yaml`, image `ghcr.io/arber1108/css-hack-apertus-challenge`) | FastAPI (`src/api`), STT (`src/stt`, faster-whisper), TTS (`src/tts`, Qwen3-TTS on PyTorch CPU wheels), one uvicorn worker | CPU: ~2 GB RAM for STT plus ~3 GB for TTS (float32); image before TTS 3.2 GB to download, 4.2 GB on disk (3.1 GB of it weights), with TTS the image is 7.1 GB, 6.2 GB of it model weights (team measurement 5 Dec, **TODO** record with commit in §7.4); RAM with TTS loaded 8–10 GB (estimate); optional NVIDIA GPU. TTS on CPU is much slower than real time: working, but for the demo use the Mac | Weights baked into the image from a pinned revision, `HF_HUB_OFFLINE=1`, runs as non-root UID 10001; see [§7.4](#74-build-and-delivery-ci)|
| Dev Mac (Apple Silicon) | Same app, STT via mlx-whisper (8-bit), TTS via mlx-audio (bf16) | ~2 GB RAM for STT, ~2.5 GB for TTS, Metal GPU | `uv run python -m src.start` |

**Where Apertus runs now.** During the hackathon the model runs at CSCS and we
reach it through the Keera Gateway. It is the only call that leaves the
application host. Setup from a fresh clone: [setup-inference.md](../setup-inference.md).

**Swapping the endpoint.** The application knows the model only as an
OpenAI-compatible endpoint, given by `LLM_BASE_URL`, `LLM_API_KEY` and
`LLM_NAME`. Moving to a self-hosted target means changing these values and no
code. Apertus v1.5 can be served with vLLM through the swiss-ai image
`ghcr.io/swiss-ai/vllm_apertus_1.5_release`, which exposes the same API (see
[resources.md](../resources.md#apertus-models)). We have not run this ourselves
yet, and the GPU requirements for 70B are not measured.

## 7.3 Dependencies: build time vs. runtime

> Separate these explicitly — it is what makes the air-gapped claim checkable.
> Anything that must be reachable at runtime is a constraint on deployment;
> anything needed only to build can be vendored beforehand.

| Dependency | Build time | Runtime | Self-hostable | Licence |
| --- | --- | --- | --- | --- |
| Apertus v1.5 weights / endpoint | | ✅ | ✅ | Apache-2.0 + Apertus Acceptable Use Policy |
| ASR model `gcoli/whisper-large-v3-swiss-german-mit` (CTranslate2 copy in `ct2/`, MLX 8-bit build on Mac) | ✅ download from Hugging Face during `docker build` | ✅ read from local disk only | ✅ | MIT |
| TTS model `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` (PyTorch in Docker; MLX build `mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-bf16` on Mac) | ✅ download from Hugging Face during `docker build` (pinned revision) | ✅ read from local disk only | ✅ | Apache-2.0 |
| PyTorch CPU wheels, `qwen-tts` (dependency group `tts`, Linux only) | ✅ `uv sync --group tts` during `docker build` | ✅ local | ✅ | BSD-3, Apache-2.0 |
| ffmpeg (audio decoding) | ✅ apt package | ✅ local binary | ✅ | LGPL/GPL |
| Base images `python:3.12-slim`, `ghcr.io/astral-sh/uv` (pinned by digest) | ✅ pulled during `docker build` | ✅ python only, uv not in the final image | ✅ | PSF / MIT, Apache-2.0 |
| Embedding model `BAAI/bge-m3` and the search index (AD11) | ✅ weights downloaded and index built from `src/knowledge/` during `docker build` | ✅ local disk only | ✅ | MIT |
| Source corpus `src/knowledge/` (46 files, each with URL and retrieval date) | ✅ fetched by `scripts/build_knowledge.py`, committed; checksums and index checked in CI (CSS-179) | ✅ files in the image | ✅ | federal pages free to use with source, laws not protected (URG Art. 5), CSS pages named by CSS as challenge sources |

## 7.4 Build and delivery (CI)

There is **one environment**: `main`, one image, no deploy target (AD7). No dev, staging or
prod, no GitHub Environments, no Kubernetes. "CD" ends at a published image; nothing is
deployed. The live demo runs natively on a Mac with MLX (AD3), not from the image.

`.github/workflows/ci.yml` runs on every push to `main` and every pull request:

| Job | When | What | Timeout |
| --- | --- | --- | --- |
| `test` | always | `uv sync --frozen --no-group search`, `uv run --no-group search pytest` (skips `-m model`: the real STT model never runs in CI, runners are CPU-only); uv cache keyed on `uv.lock` | 10 min |
| `changes` | always | Decides whether the change touches anything but `docs/**` and `*.md` (`*.md` under `src/`, prompts and knowledge base, counts as code); if not, the image jobs are skipped | 5 min |
| `docker` | pull requests | Builds the image (`linux/amd64`, no push), reads the registry build cache, smoke test | 20 min |
| `publish` | push to `main` | Same build and smoke test, writes the registry cache, then pushes `:<commit SHA>` and `:latest` to GHCR | 30 min |

`test` and the image jobs run in parallel. The smoke test (`.github/smoke-test.sh`) starts the
container with the `compose.yaml` hardening, checks it is not root and waits up to 120 s for
`GET /health` to return `status: ok`; no `LLM_*` values, no transcription. CI needs no secrets
besides `GITHUB_TOKEN` and calls no model service: tests marked `model` are skipped, and no
test calls Apertus. `test` installs ffmpeg from apt, as the `Dockerfile` does.

**Security.** Workflow default permission `contents: read`; only `publish` gets
`packages: write`, and it runs only on a push to `main`, so pull requests (and forks) never
hold a token that can write packages. The registry login uses the built-in `GITHUB_TOKEN`, no
other secrets. Every action is pinned to a commit SHA, checkout runs with
`persist-credentials: false`, no `pull_request_target`. Pull requests cancel their superseded
runs; runs on `main` are never cancelled. The image is pushed only after the smoke test passed.

**Image** (`Dockerfile`, multi-stage). Base images (`python:3.12-slim`, `ghcr.io/astral-sh/uv`)
pinned by digest; STT weights pinned to Hugging Face revision `c27284d` (§8.6). The `weights`
stage depends only on that revision, so a dependency or code change never downloads the 3 GB
again; a `widget` stage builds the chat widget with Node (pinned by digest) and only its
`dist/` is copied. The final stage holds Python, ffmpeg, the weights, the virtualenv, `src` and
the widget (in that order, rarely changed first), owned by root and run as UID 10001. uv and its caches stay in the
build stages. Measured on the image of 4 Dec 2026 (`linux/amd64`): 3.2 GB compressed in the
registry, 4.2 GB unpacked, made up of weights 3.1 GB, virtualenv 0.5 GB, ffmpeg 0.5 GB and the
Python base 0.1 GB. The build cache lives in GHCR (`:buildcache`, `mode=max`), because the weights
layer would fill the 10 GB GitHub Actions cache.

**Run locally:** `docker compose up --build` (one service, port on `127.0.0.1` only,
`read_only` with a `tmpfs` for `/tmp`, `cap_drop: [ALL]`, `no-new-privileges`). Or pull the
published image, see the README.

**Not done:** build provenance and SBOM attestations (the image is pushed with `docker push`
after the smoke test so a broken image is never published, and the docker exporter cannot carry
attestations); image vulnerability scan. The GHCR package must be set to public once by the
repository owner.


## 7.5 Scaling plan (CSS-39)

**Measured** on 4 Dec 2026 with `scripts/load_test.py` (how to run it and raw reports:
[docs/scalability/](../scalability/README.md)). Server: the Docker image (§7.4), faster-whisper
on CPU int8, Docker VM with 4 vCPU and 3.8 GB, on an Apple M4. Apertus 70B through the Keera
gateway. 1, 5 and 10 users at once, one request each, no errors.

| Users at once | STT p50 / max (s) | STT per min | Answer p50 / max (s) | Answers per min |
| --- | --- | --- | --- | --- |
| 1 | 12.2 / 12.2 | 4.9 | 33.0 / 33.0 | 1.8 |
| 5 | 38.1 / 61.5 | 4.9 | 15.4 / 44.2 | 6.8 |
| 10 | 71.6 / 129.1 | 4.6 | 12.8 / 42.9 | 14.0 |

**What it shows.**

- **STT is the bottleneck.** One instance transcribes one request at a time (a lock in
  `src/stt/backends.py`, one model in memory), so throughput stays at about 5 requests per minute
  whatever the load, and waiting time grows with the queue: the 10th caller waits about 2 minutes.
  One CSS test audio (21 s on average) takes about 12 s on 4 CPU cores.
- **The answer step scales with the number of callers** up to 10: throughput grows from 1.8 to
  14 answers per minute, and the median stays at 13 to 15 s. Its limit is the gateway, not our
  backend (one call blocks one thread of FastAPI's thread pool, 40 by default). The single 33 s at
  1 user is gateway variance (the gateway is shared by about 150 teams); 10 calls is too few for a
  stable p95.
- **The backend is stateless.** The server stores no conversation (CSS-30, AD10): the browser
  sends the history with each turn. So any number of identical containers can run behind a load
  balancer with no shared state and no sticky sessions.

**How to scale.** Scale STT out, not up: more containers with one uvicorn worker each (every
worker loads its own model, about 2 GB RAM), behind a load balancer. The answer step needs no
change on our side; its capacity is the Apertus deployment (vLLM, §7.2).

**Rough sizing** (assumptions marked, not measured):

| Assumption | Value |
| --- | --- |
| One voice turn | ~20 s of audio, ~12 s of STT on 4 CPU cores (measured) |
| A caller asks one question per minute while talking to the bot | assumption |
| GPU (faster-whisper float16) is about 10x faster than 4 CPU cores | assumption, not measured |

- One CPU container (4 cores) serves about **5 callers at once** with a short queue.
- 50 callers at once: about 10 CPU containers (40 cores, ~20 GB RAM), or 1 GPU with a few STT
  workers.
- The Apertus side is sized separately (70B on vLLM needs several datacenter GPUs; not sized by us,
  see §7.2). All of it fits a Swiss on-premise or sovereign-cloud setup (§7.1): nothing in the
  scaling plan needs an external service.

**Not yet measured:** a GPU, more than 10 callers at once and TTS on a CPU-only host. MLX on the Mac
is measured (speech to text 1.3 to 1.7 s per question, [eval.md](../eval.md)); the answer step
is measured through the endpoint in the demo latency baseline (CSS-100) and the quality run (CSS-123).

## 7.6 Scaling to 1 million users (CSS-75)

Full math, assumptions and cost: [docs/scalability/one-million-users.md](../scalability/one-million-users.md).
Measured per-turn costs (CSS-100, CSS-97, §7.5) are turned into a sizing; nothing was load-tested at this scale.

**Load (assumptions):** 1 million users, 2 sessions per user per year, 20 % of them in the busiest month,
peak hour 3x the average, 3 questions and 4 min per session → **5,500 sessions per hour, about 360 callers at
once, 4.6 turns per second**. Because a turn takes 4.7 s (median, measured), only **about 22 turns are in work at
any moment**. Stress case x 10: 46 turns per second.

```mermaid
flowchart LR
    subgraph dev["Caller's device"]
        w["Chat widget<br/>history stays here"]
    end
    subgraph swiss["CSS on-premise or Swiss cloud, 2 sites, no external API"]
        lb["Load balancer<br/>(TLS)"]
        subgraph app["App tier: stateless, 3+ containers"]
            a["FastAPI · guardrails<br/>calculator · BM25 + bge-m3"]
        end
        stt["STT pool<br/>Whisper Swiss German<br/>6 GPU workers"]
        tts["TTS pool<br/>Qwen3-TTS<br/>17 GPUs, optional"]
        r8["vLLM Apertus 8B<br/>router, calculator inputs<br/>2 H100"]
        r70["vLLM Apertus 70B<br/>answer<br/>8–12 H100"]
    end
    w -- "question + last 5 exchanges" --> lb --> a
    a --> stt
    a --> tts
    a -- "LLM_NAME_FAST" --> r8
    a -- "LLM_NAME" --> r70
```

| Stage | Load at design peak | Instances | Basis |
| --- | --- | --- | --- |
| Apertus 70B | 3.4 calls/s, ~17 in flight | 12 H100 BF16 / 8 H100 FP8 (incl. 1 spare replica) | compute estimate (~6,000 prompt tokens per call) and a published 70B benchmark, the higher of the two |
| Apertus 8B | 6.4 calls/s | 2 H100 | estimate |
| Speech to text | 3.2/s | 6 GPU workers, or 55 CPU containers | measured 1.3 s (GPU) / 12 s (CPU) per question |
| Text to speech | 2.3/s, 92 s of speech per second | 17 GPUs | estimate (least known) |
| App tier | 22 turns in work | 3 containers | stateless, 40 calls per worker |

**Why it scales:** the server keeps no conversation (AD10), so any container answers any turn: no shared database,
no sticky sessions. Each model is its own pool behind the OpenAI-compatible URL and scales on its own; vLLM batches
calls from all containers. Step 1 works today without code changes (copies of the image, own vLLM, only
`LLM_BASE_URL` changes, §7.1); step 2 moves STT and TTS out of the app container into their own pools (not built).

**Bottleneck:** the Apertus 70B prefill. Levers: FP8 (half the compute, a third fewer GPUs), vLLM prefix caching of the fixed
prompt parts, an answer cache for frequent general questions, the 8B for simple explain questions (each needs the
CSS gate). TTS is optional and can be switched off under overload (`TTS_ENABLED=0`); the text stays the answer.

**Cost (order of magnitude):** 14 H100 + 23 L40S at Swiss cloud list prices, always on at peak capacity: about
CHF 45,000 to 55,000 per month, **about CHF 0.05 per user per month**.

---

[← 6. Runtime View](06-runtime-view.md) · [Overview](README.md) · [8. Cross-cutting Concepts →](08-crosscutting-concepts.md)
