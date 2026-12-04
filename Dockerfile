# CSS voicebot backend: FastAPI + Swiss German speech to text (faster-whisper, CPU or CUDA).
#
#   docker build -t css-voicebot .
#   docker run --rm -p 8000:8000 css-voicebot        # then open http://localhost:8000
#
# The STT weights (gcoli/whisper-large-v3-swiss-german-mit, MIT, CTranslate2 copy, ~3 GB) are
# downloaded at build time. At runtime the container needs no internet access.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

ARG STT_MODEL_REPO=gcoli/whisper-large-v3-swiss-german-mit
RUN uv run --no-sync hf download "$STT_MODEL_REPO" --include "ct2/*" --local-dir /models/stt

COPY src ./src

ENV STT_BACKEND=faster-whisper \
    STT_MODEL=/models/stt \
    HF_HUB_OFFLINE=1 \
    PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=120s CMD python -c "import urllib.request,json,sys; sys.exit(0 if json.load(urllib.request.urlopen('http://localhost:8000/health'))['status']=='ok' else 1)"
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
