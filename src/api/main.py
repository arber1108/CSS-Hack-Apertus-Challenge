"""HTTP API of the voicebot.

    uv run uvicorn src.api.main:app --port 8000

GET  /          record page for testing speech to text in the browser
POST /api/stt   multipart field "audio" (any format ffmpeg reads) -> stage-1 JSON
GET  /health    status plus the active STT model, runtime and device
GET  /widget/   chat widget <css-voicebot> (Angular Element), built from frontend/ with `npm run build`

CORS: CORS_ORIGINS (comma-separated) lists the hosts that may embed the widget and call the API
from another origin. Default: the Angular dev server.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, Field

from src import answer as answer_pipeline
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


@app.get("/", include_in_schema=False)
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


class AnswerRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    lang: str | None = None  # UI language or detected dialect; the text's own language wins
    # Earlier turns, [{"role": "user"|"assistant", "content": ...}], kept in the browser (CSS-27, CSS-30).
    # The pipeline uses the last 5 exchanges; the cap only bounds the request.
    history: list[dict[str, str]] | None = Field(default=None, max_length=40)


@app.post("/api/answer")
def answer(body: AnswerRequest) -> dict:
    """Stage 2 for one text turn (src/answer.py): answer JSON of stage-2 §6 with sources and checks.

    No transcript in the logs (guardrails.md G6, until CSS-30 decides).
    """
    try:
        record = answer_pipeline.respond(body.text, body.lang, body.history)
    except RouterError:
        log.exception("answer failed")
        raise HTTPException(502, detail={"code": "llm_unavailable"}) from None
    result = record["answer"]
    log.info("answer route=%s checks_failed=%s", result.get("route"),
             [c["id"] for c in result.get("checks", []) if not c["passed"]])
    return result
