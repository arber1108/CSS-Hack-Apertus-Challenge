"""HTTP API of the voicebot.

    uv run uvicorn src.api.main:app --port 8000

GET  /          the MVP: redirects to the chat widget (/widget/) once it is built, else the record page
GET  /record    record page for testing speech to text in the browser
POST /api/stt   multipart field "audio" (any format ffmpeg reads) -> stage-1 JSON
GET  /health    status plus the active STT model, runtime and device
GET  /widget/   chat widget <css-voicebot> (Angular Element), built from frontend/ with `npm run build`

CORS: CORS_ORIGINS (comma-separated) lists the hosts that may embed the widget and call the API
from another origin. Default: the Angular dev server.
"""

from __future__ import annotations

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, Field

from src import answer as answer_pipeline
from src.profile import from_request
from src.router import RouterError
from src.stt import AudioError, Settings, SttResult, SttService
from src.stt.backends import load_backend

log = logging.getLogger("voicebot")
STATIC = Path(__file__).parent / "static"
WIDGET = Path(__file__).parents[2] / "frontend" / "dist" / "voicebot-widget"  # same path in Docker (/app)
DEFAULT_CORS_ORIGINS = "http://localhost:4200,http://127.0.0.1:4200"

# What the user sees (docs/stage-1-speech-to-text.md section 8), German and French.
USER_MESSAGES = {
    "too_short": {
        "de": "Ich habe Sie leider nicht verstanden. Können Sie die Frage bitte wiederholen?",
        "fr": "Je ne vous ai malheureusement pas compris. Pouvez-vous répéter la question ?",
    },
    "empty_audio": {
        "de": "Es ist keine Aufnahme angekommen. Bitte versuchen Sie es noch einmal.",
        "fr": "Aucun enregistrement n'a été reçu. Veuillez réessayer.",
    },
    "unreadable_audio": {
        "de": "Die Aufnahme konnte nicht gelesen werden. Bitte versuchen Sie es noch einmal oder tippen Sie Ihre Frage.",
        "fr": "L'enregistrement n'a pas pu être lu. Veuillez réessayer ou taper votre question.",
    },
    "too_large": {
        "de": "Die Aufnahme ist zu gross. Bitte stellen Sie eine kürzere Frage.",
        "fr": "L'enregistrement est trop volumineux. Veuillez poser une question plus courte.",
    },
    "stt_unavailable": {
        "de": "Die Spracherkennung ist gerade nicht verfügbar. Sie können Ihre Frage eintippen.",
        "fr": "La reconnaissance vocale n'est pas disponible. Vous pouvez taper votre question.",
    },
}


def _error(status: int, code: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": USER_MESSAGES[code]})


@asynccontextmanager
async def lifespan(app: FastAPI):
    if getattr(app.state, "stt", None) is None:  # tests inject their own service
        settings = Settings.from_env()
        service = SttService(load_backend(settings), settings)
        service.warm_up()
        app.state.stt = service
        log.info("STT ready: %s", service.backend.name)
    yield


app = FastAPI(title="CSS Voicebot", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get("CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
if WIDGET.is_dir():  # only after `npm run build` in frontend/
    app.mount("/widget", StaticFiles(directory=WIDGET, html=True), name="widget")


@app.get("/", include_in_schema=False, response_model=None)
def home() -> FileResponse | RedirectResponse:
    # One URL for the demo: the chat widget with Apertus answers. Without a build, the STT test page.
    if WIDGET.is_dir():
        return RedirectResponse("/widget/")
    return record_page()


@app.get("/record", include_in_schema=False)
def record_page() -> FileResponse:
    return FileResponse(STATIC / "record.html")


@app.get("/health")
def health(request: Request) -> dict:
    stt: SttService | None = getattr(request.app.state, "stt", None)
    return {"status": "ok" if stt else "starting", "stt": stt.backend.info if stt else None}


@app.post("/api/stt", response_model=SttResult)
def speech_to_text(request: Request, audio: UploadFile = File(...)) -> SttResult:
    stt: SttService | None = getattr(request.app.state, "stt", None)
    if stt is None:
        raise _error(503, "stt_unavailable")
    limit = int(stt.settings.max_upload_mb * 2**20)
    data = audio.file.read(limit + 1)
    if len(data) > limit:
        raise _error(413, "too_large")
    try:
        return stt.transcribe(data)
    except AudioError as e:
        raise _error(422, e.code) from None
    except Exception:
        log.exception("STT failed")  # no audio or transcript in logs
        raise _error(503, "stt_unavailable") from None


class ProfileIn(BaseModel):
    deductible: int | None = Field(default=None, ge=0, le=2500)
    paid: float = Field(default=0, ge=0, le=3200)
    is_child: bool = False


class AnswerRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    lang: str | None = None  # UI language or detected dialect; the text's own language wins
    # Earlier turns, [{"role": "user"|"assistant", "content": ...}], kept in the browser (CSS-27, CSS-30).
    # The pipeline uses the last 5 exchanges; the cap only bounds the request.
    history: list[dict[str, str]] | None = Field(default=None, max_length=40)
    # Context bar of the widget (CSS-71): {"deductible", "paid", "is_child"}. Kept in the browser,
    # never stored or logged here (CSS-30).
    profile: ProfileIn | None = None


def turn_log(record: dict, latency_ms: int) -> dict:
    """The only thing logged per answer turn (CSS-30, guardrails.md G6): route, check results, latency.

    Built from a whitelist, so no transcript, history, answer text, amount or name can reach the logs.
    """
    result = record.get("answer") or {}
    router = record.get("router") or {}
    return {
        "route": result.get("route"),
        "router_label": router.get("label"),
        "router_confidence": router.get("confidence"),
        "guardrails_triggered": list(result.get("guardrails_triggered") or []),
        "not_sure_reasons": list(result.get("not_sure_reasons") or []),
        "checks": {c["id"]: bool(c["passed"]) for c in result.get("checks") or [] if "id" in c},
        "source_ids": [s["id"] for s in result.get("sources") or [] if isinstance(s, dict) and "id" in s],
        "latency_ms": latency_ms,
    }


@app.post("/api/answer")
def answer(body: AnswerRequest) -> dict:
    """Stage 2 for one text turn (src/answer.py): answer JSON of stage-2 §6 with sources and checks.

    The server stores nothing of the conversation (CSS-30): the history comes from the browser with
    each request, and the log line holds only turn_log().
    """
    start = time.perf_counter()
    try:
        profile = from_request(body.profile.model_dump() if body.profile else None)
    except ValueError:
        raise HTTPException(422, detail={"code": "invalid_profile"}) from None
    try:
        record = answer_pipeline.respond(body.text, body.lang, body.history, profile=profile)
    except RouterError as error:
        # Only the error type: a model error message can echo the caller's words (CSS-30).
        log.error("answer failed: %s latency_ms=%d", type(error).__name__, (time.perf_counter() - start) * 1000)
        raise HTTPException(502, detail={"code": "llm_unavailable"}) from None
    latency_ms = round((time.perf_counter() - start) * 1000)
    log.info("answer %s", json.dumps(turn_log(record, latency_ms), ensure_ascii=False))
    return record["answer"]
