# syntax=docker/dockerfile:1
# CSS voicebot backend: FastAPI + Swiss German speech to text (faster-whisper, CPU or CUDA).
#
#   docker compose up --build                       # then open http://localhost:8000
#                                                   # chat widget: http://localhost:8000/widget/
#   docker build -t css-voicebot . && docker run --rm -p 127.0.0.1:8000:8000 css-voicebot
#
# The STT weights (gcoli/whisper-large-v3-swiss-german-mit, MIT, CTranslate2 copy, ~3 GB) are
# downloaded at build time from a pinned revision. At runtime the container needs no internet.
#
# Stages (arc42 7.4):
#   weights  downloads the weights; depends only on the revision below, so a dependency or code
#            change never invalidates the 3 GB layer.
#   deps     builds the virtualenv with uv from uv.lock.
#   widget   builds the chat widget <css-voicebot> (Angular Element); only dist/ is kept.
#   final    python + ffmpeg + weights + virtualenv + src + widget, runs as non-root UID 10001.
#            uv, its caches and the download tooling stay in the build stages.

# Base images pinned by digest (multi-arch index). Update tag and digest together.
ARG PYTHON_IMAGE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb
ARG NODE_IMAGE=node:24-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f

FROM ${UV_IMAGE} AS uv

# --- weights -------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS weights
COPY --from=uv /uv /uvx /usr/local/bin/
ENV UV_PYTHON_DOWNLOADS=never
# Same revision as arc42 8.6. Changing it is the only thing that rebuilds this stage.
ARG STT_MODEL_REPO=gcoli/whisper-large-v3-swiss-german-mit
ARG STT_MODEL_REVISION=c27284d77cd25492caf2deab96555dd3abad05aa
RUN --mount=type=cache,target=/root/.cache/uv \
    uvx --from "huggingface-hub==2.5.0" hf download "$STT_MODEL_REPO" \
        --revision "$STT_MODEL_REVISION" --include "ct2/*" --local-dir /models/stt \
    && rm -rf /models/stt/.cache

# --- deps ----------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS deps
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-dev --no-install-project

# --- widget --------------------------------------------------------------------------------
FROM ${NODE_IMAGE} AS widget
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

# --- final ---------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE}

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin app

# Rarely changed first: weights (only on a new revision), then dependencies, then code and widget.
# Files stay owned by root, so UID 10001 can read /app and /models but not write them.
COPY --from=weights /models/stt /models/stt
COPY --from=deps /app/.venv /app/.venv
WORKDIR /app
COPY src ./src
COPY --from=widget /frontend/dist/voicebot-widget ./frontend/dist/voicebot-widget

ENV STT_BACKEND=faster-whisper \
    STT_MODEL=/models/stt \
    HF_HUB_OFFLINE=1 \
    HF_HOME=/tmp/huggingface \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=120s CMD ["python", "-c", "import urllib.request,json,sys; sys.exit(0 if json.load(urllib.request.urlopen('http://localhost:8000/health'))['status']=='ok' else 1)"]
# One worker: each extra worker loads its own copy of the STT model (~2 GB RAM).
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
