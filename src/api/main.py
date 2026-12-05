"""HTTP API of the voicebot.

    uv run uvicorn src.api.main:app --port 8000

GET  /          the MVP: redirects to the chat widget (/widget/) once it is built, else the record page
GET  /record    record page for testing speech to text in the browser
POST /api/stt   multipart field "audio" (any format ffmpeg reads) -> stage-1 JSON
POST /api/bill/answer  JSON {pdf_base64, text?, lang?}; only the two challenge sample PDFs
POST /api/tts   {"text", "lang"} -> the checked answer read aloud, streamed WAV (mono 16-bit, 24 kHz), CSS-70
GET  /health    status plus the active STT and TTS models, runtimes and devices
GET  /pipeline  live view of every answer turn (guardrails, router, search, 70B, checks); only with PIPELINE_TRACE=1
GET  /api/trace server-sent events for /pipeline (src/trace.py); only with PIPELINE_TRACE=1
GET  /widget/   chat widget <css-voicebot> (Angular Element), built from frontend/ with `npm run build`

CORS: CORS_ORIGINS (comma-separated) lists the hosts that may embed the widget and call the API
from another origin. Default: the Angular dev server.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
import queue
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import anyio.to_thread
from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, Field

from src import answer as answer_pipeline
from src import trace
from src.retrieval import context as retrieval_context
from src.profile import from_request
from src.router import RouterError
from src.sample_bill import SampleBillError, read_sample_bill
from src.stt import AudioError, Settings, SttResult, SttService
from src.stt.service import SttBusy
from src.stt.backends import load_backend
from src.tts import TtsService, TtsSettings
from src.tts.backends import load_backend as load_tts_backend
from src.tts.service import wav_header

log = logging.getLogger("voicebot")
STATIC = Path(__file__).parent / "static"
WIDGET = Path(__file__).parents[2] / "frontend" / "dist" / "voicebot-widget"  # same path in Docker (/app)
DEFAULT_CORS_ORIGINS = "http://localhost:4200,http://127.0.0.1:4200"
BILL_BODY_LIMIT = 140_000
BILL_DEFAULT_QUESTION = {
    "de": "Wie ist diese Musterabrechnung aufgeteilt, und stimmt die Rechnung?",
    "fr": "Comment ce décompte type est-il réparti, et le calcul est-il correct ?",
    "it": "Come è ripartito questo conteggio di esempio, e il calcolo è corretto?",
}
BILL_ERRORS = {
    "too_large": {"de": "Das Muster-PDF ist zu gross.", "fr": "Le PDF d'exemple est trop volumineux.",
                  "it": "Il PDF di esempio è troppo grande."},
    "invalid_pdf": {"de": "Bitte wählen Sie eines der zwei synthetischen Muster-PDFs.",
                    "fr": "Veuillez choisir l'un des deux PDF d'exemple synthétiques.",
                    "it": "Selezioni uno dei due PDF di esempio sintetici."},
    "unreadable_pdf": {"de": "Die Beträge im Muster-PDF konnten nicht zuverlässig gelesen werden.",
                       "fr": "Les montants du PDF d'exemple n'ont pas pu être lus de manière fiable.",
                       "it": "Gli importi nel PDF di esempio non possono essere letti in modo affidabile."},
}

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
    "tts_unavailable": {
        "de": "Die Sprachausgabe ist gerade nicht verfügbar. Die Antwort steht im Chat.",
        "fr": "La sortie vocale n'est pas disponible. La réponse est affichée dans le chat.",
    },
    "nothing_to_say": {
        "de": "Dieser Text enthält nichts zum Vorlesen.",
        "fr": "Ce texte ne contient rien à lire.",
    },
}


def _error(status: int, code: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": USER_MESSAGES[code]})


def _bill_error(status: int, code: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": BILL_ERRORS[code]})


@asynccontextmanager
async def lifespan(app: FastAPI):
    if getattr(app.state, "stt", None) is None:  # tests inject their own service
        settings = Settings.from_env()
        service = SttService(load_backend(settings), settings)
        service.warm_up()
        app.state.stt = service
        log.info("STT ready: %s", service.backend.name)
    if not hasattr(app.state, "tts"):  # tests set their own (or None)
        app.state.tts = None
        _preload_transformers()
        # In the background: the chat works (text only) while the voice loads, and /health is "ok" early.
        threading.Thread(target=load_tts, args=(app,), name="tts-load", daemon=True).start()
    # Hybrid search (AD11): load the index and bge-m3 now, not on the first question. In the background,
    # so /health answers early; a question before it is ready waits for the same load.
    threading.Thread(target=load_search, name="search-load", daemon=True).start()
    yield


def _preload_transformers() -> None:
    """Resolve transformers' lazy imports once, before the TTS and search threads load in parallel.

    Both import it at the same time otherwise, and one of them can then get "cannot import name
    'AutoTokenizer'": the voice silently fails to load (seen with `--group search` on the Mac).
    """
    try:
        from transformers import AutoTokenizer  # noqa: F401
    except Exception:  # not installed (slim setups): nothing to race on
        pass


def load_search() -> None:
    try:
        ready = retrieval_context.warm_up()
    except Exception:
        log.exception("hybrid search not available, answers use the full context")
        return
    log.info("hybrid search %s", "ready" if ready else "off or no index: full context")


def load_tts(app: FastAPI) -> None:
    """The voice is an add-on (CSS-70): if it is off or cannot load, the bot answers in text only."""
    settings = TtsSettings.from_env()
    if not settings.enabled:
        app.state.tts_status = "off"
        log.info("TTS disabled (TTS_ENABLED=0)")
        return
    app.state.tts_status = "loading"
    try:
        service = TtsService(load_tts_backend(settings), settings)
        service.warm_up()
    except Exception:
        app.state.tts_status = "failed"
        log.exception("TTS not available, answers stay text only")
        return
    app.state.tts = service
    app.state.tts_status = "ready"
    log.info("TTS ready: %s", service.backend.name)


app = FastAPI(title="CSS Voicebot", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get("CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    """422 without the rejected value (CSS-121): FastAPI echoes `input`, which can be the caller's text."""
    detail = [{k: e[k] for k in ("type", "loc", "msg") if k in e} for e in error.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


if WIDGET.is_dir():  # only after `npm run build` in frontend/
    app.mount("/widget", StaticFiles(directory=WIDGET, html=True), name="widget")


@app.get("/", include_in_schema=False, response_model=None)
def home(request: Request) -> FileResponse | RedirectResponse:
    # One URL for the demo: the chat widget with Apertus answers. Without a build, the STT test page.
    # The query stays (CSS-133: `/?dialect=1` shows the Mundart switch, `/?no-stream` ...).
    if WIDGET.is_dir():
        query = request.url.query
        return RedirectResponse("/widget/" + (f"?{query}" if query else ""))
    return record_page()


@app.get("/record", include_in_schema=False)
def record_page() -> FileResponse:
    return FileResponse(STATIC / "record.html")


@app.get("/health")
def health(request: Request) -> dict:
    stt: SttService | None = getattr(request.app.state, "stt", None)
    tts: TtsService | None = getattr(request.app.state, "tts", None)
    # tts: None while loading, when off (TTS_ENABLED=0) or when it failed; tts_status says which.
    return {"status": "ok" if stt else "starting", "stt": stt.backend.info if stt else None,
            "tts": tts.backend.info if tts else None,
            "tts_status": "ready" if tts else getattr(request.app.state, "tts_status", "off")}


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
    except Exception as error:
        log.error("STT failed: %s", type(error).__name__)  # type only: no audio or transcript in logs (CSS-121)
        raise _error(503, "stt_unavailable") from None


class PartialOut(BaseModel):
    text: str


@app.post("/api/stt/partial", response_model=PartialOut)
def speech_to_text_partial(request: Request, audio: UploadFile = File(...),
                           lang: str | None = Form(None)) -> PartialOut:
    """CSS-171: provisional transcript while recording. Best effort: 409 when the model is busy
    (the widget just waits for the next try), 404 when switched off (STT_PARTIAL=0). Nothing is logged."""
    stt: SttService | None = getattr(request.app.state, "stt", None)
    if stt is None:
        raise _error(503, "stt_unavailable")
    if not stt.settings.partial:
        raise HTTPException(status_code=404)
    limit = int(stt.settings.max_upload_mb * 2**20)
    data = audio.file.read(limit + 1)
    if len(data) > limit:
        raise _error(413, "too_large")
    try:
        return PartialOut(text=stt.transcribe_partial(data, lang))
    except SttBusy:
        raise HTTPException(status_code=409, detail="busy") from None
    except AudioError as e:
        raise _error(422, e.code) from None
    except Exception as error:
        log.error("STT partial failed: %s", type(error).__name__)  # type only (CSS-121)
        raise _error(503, "stt_unavailable") from None


class ProfileIn(BaseModel):
    deductible: int | None = Field(default=None, ge=0, le=2500)
    paid: float = Field(default=0, ge=0, le=3200)
    is_child: bool = False


class AnswerRequest(BaseModel):
    # At least one character that is not a space (CSS-122: "   " reached respond() and gave a 500).
    text: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    lang: str | None = Field(default=None, max_length=16)  # UI language or detected dialect; the text's own language wins
    # Earlier turns, [{"role": "user"|"assistant", "content": ...}], kept in the browser (CSS-27, CSS-30).
    # The pipeline uses the last 5 exchanges; the cap only bounds the request.
    # Each value at most 4,000 characters (CSS-122): 40 turns of any size made the body unbounded; the
    # pipeline keeps only 600 characters per turn anyway (src/answer.py, recent_history()).
    history: list[dict[str, Annotated[str, Field(max_length=4000)]]] | None = Field(default=None, max_length=40)
    # Context bar of the widget (CSS-71): {"deductible", "paid", "is_child"}. Kept in the browser,
    # never stored or logged here (CSS-30).
    profile: ProfileIn | None = None
    # "Einfacher erklären" (CSS-81): a fixed value only, never free text into the prompt.
    style: Literal["simple"] | None = None
    # CSS-133 experiment: "gsw" answers a German turn in Swiss German. A fixed value only; off when missing.
    dialect: Literal["gsw"] | None = None


# Step names of record["timings"] (src/answer.py _timed) that may reach the log and the
# Server-Timing header (CSS-100). Anything else is dropped, so no text can ride along as a name.
LOGGED_STEPS = ("router", "8b", "search", "70b")


def step_seconds(record: dict) -> dict[str, float]:
    """Seconds per whitelisted step, summed over calls (two 70B calls add up): {"router": 0.4, ...}."""
    steps: dict[str, float] = {}
    for t in record.get("timings") or []:
        name, seconds = t.get("step"), t.get("s")
        if name in LOGGED_STEPS and isinstance(seconds, (int, float)) and not isinstance(seconds, bool):
            steps[name] = round(steps.get(name, 0.0) + float(seconds), 2)
    return steps


def server_timing(record: dict) -> str:
    """Server-Timing header value, e.g. 'router;dur=412, 70b;dur=6900' (milliseconds, CSS-100)."""
    return ", ".join(f"{name};dur={round(s * 1000)}" for name, s in step_seconds(record).items())


def turn_log(record: dict, latency_ms: int) -> dict:
    """The only thing logged per answer turn (CSS-30, guardrails.md G6): route, check results, latency.

    Built from a whitelist, so no transcript, history, answer text, amount or name can reach the logs.
    `steps` holds the seconds per pipeline step, keyed only by the names in LOGGED_STEPS (CSS-100).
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
        "steps": step_seconds(record),
        "style": record.get("style"),
    }


def trace_start(body: "AnswerRequest") -> dict:
    """What /pipeline shows when a turn starts (only with PIPELINE_TRACE=1; nothing is stored, src/trace.py)."""
    return {"text": body.text, "lang": body.lang, "history_turns": len(body.history or []),
            "profile": bool(body.profile), "style": body.style, "dialect": body.dialect}


def trace_final(record: dict, latency_ms: int, **extra: object) -> dict:
    """What /pipeline shows when a turn ends: the turn_log() fields plus the answer itself."""
    result = record.get("answer") or {}
    chart = result.get("chart") or {}
    return {**turn_log(record, latency_ms), **extra,
            "router": record.get("router"),
            "answer_text": result.get("answer_text"),
            "checks_detail": [{"id": c.get("id"), "rule": c.get("rule"), "passed": c.get("passed"),
                               "detail": c.get("detail")} for c in result.get("checks") or []],
            "clarify_kind": result.get("clarify_kind"),
            "handover": bool(result.get("handover")),
            "chart": chart.get("typ") or chart.get("type") if isinstance(chart, dict) else None,
            "calculated": record.get("calculator_output") is not None}


@app.get("/pipeline", include_in_schema=False)
def pipeline_page() -> FileResponse:
    """Live view of the answer pipeline (demo, pitch). 404 unless PIPELINE_TRACE=1."""
    if not trace.enabled():
        raise HTTPException(404, detail={"code": "trace_off"})
    return FileResponse(STATIC / "pipeline.html")


@app.get("/api/trace", include_in_schema=False, response_class=StreamingResponse)
async def trace_events(request: Request) -> StreamingResponse:
    """Server-sent events `trace` with every pipeline event of every turn while the page is open (src/trace.py)."""
    if not trace.enabled():
        raise HTTPException(404, detail={"code": "trace_off"})
    q = trace.subscribe()

    async def events():
        try:
            yield _sse("hello", {"listeners": trace.listeners()})
            while not await request.is_disconnected():
                try:
                    item = await anyio.to_thread.run_sync(lambda: q.get(timeout=1.0))
                except queue.Empty:
                    yield ": ping\n\n"
                    continue
                yield f"event: trace\ndata: {json.dumps(item, ensure_ascii=False, default=str)}\n\n"
        finally:
            trace.unsubscribe(q)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/answer")
def answer(body: AnswerRequest, response: Response) -> dict:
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
        with trace.turn("answer", **trace_start(body)):
            record = answer_pipeline.respond(body.text, body.lang, body.history, profile=profile, style=body.style,
                                             **({"dialect_mode": body.dialect} if body.dialect else {}))
            trace.end(**trace_final(record, round((time.perf_counter() - start) * 1000)))
    except RouterError as error:
        # Only the error type: a model error message can echo the caller's words (CSS-30).
        log.error("answer failed: %s latency_ms=%d", type(error).__name__, (time.perf_counter() - start) * 1000)
        raise HTTPException(502, detail={"code": "llm_unavailable"}) from None
    except Exception as error:  # CSS-121: an unhandled error would put its message (caller text) in the server log
        log.error("answer failed: %s latency_ms=%d", type(error).__name__, (time.perf_counter() - start) * 1000)
        raise HTTPException(500, detail={"code": "internal"}) from None
    latency_ms = round((time.perf_counter() - start) * 1000)
    record["style"] = body.style
    log.info("answer %s", json.dumps(turn_log(record, latency_ms), ensure_ascii=False))
    if timing := server_timing(record):
        response.headers["Server-Timing"] = timing  # step names and ms only (scripts/demo_latency.py)
    return record["answer"]


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/api/answer/stream", response_class=StreamingResponse)
def answer_stream(body: AnswerRequest) -> StreamingResponse:
    """Like /api/answer, but the text arrives while the 70B writes it (CSS-62, arc42 AD20).

    Server-sent events: `text` {"text"} = the answer so far (complete sentences only, each after the
    sentence checks of src/answer_stream.py; the text replaces the earlier one), `reset` {} = a draft
    failed a check and the 70B writes it again: clear the text and wait (CSS-98), then exactly one
    `final` {"answer"} = the fully checked answer JSON of /api/answer, which replaces whatever was
    shown, or `error` {"code"}. Fixed replies (medical, handover, clarify) send only `final`.
    """
    try:
        profile = from_request(body.profile.model_dump() if body.profile else None)
    except ValueError:
        raise HTTPException(422, detail={"code": "invalid_profile"}) from None
    events: queue.Queue[tuple[str, dict] | None] = queue.Queue()
    start = time.perf_counter()
    first: list[float] = []

    def on_text(text: str) -> None:
        if not first:
            first.append(time.perf_counter() - start)
        events.put(("text", {"text": text}))
        trace.emit("text", text=text)

    def on_reset() -> None:
        events.put(("reset", {}))
        trace.emit("reset")

    def work() -> None:
        trace.begin("answer/stream", **trace_start(body))
        try:
            llm = answer_pipeline.Llm.from_env()
            record = answer_pipeline.respond(body.text, body.lang, body.history, profile=profile,
                                             style=body.style, llm=llm.json_call, on_text=on_text,
                                             stream=llm.stream_call, on_reset=on_reset,
                                             **({"dialect_mode": body.dialect} if body.dialect else {}))
            record["style"] = body.style
            latency_ms = round((time.perf_counter() - start) * 1000)
            info = {**turn_log(record, latency_ms), "first_text_ms": round(first[0] * 1000) if first else None}
            log.info("answer %s", json.dumps(info, ensure_ascii=False))
            # `steps`: seconds per whitelisted step, as in the log line (CSS-100, scripts/demo_latency.py).
            events.put(("final", {"answer": record["answer"], "steps": step_seconds(record)}))
            trace.end(**trace_final(record, latency_ms, first_text_ms=info["first_text_ms"]))
        except RouterError as error:
            # Only the error type: a model error message can echo the caller's words (CSS-30).
            log.error("answer failed: %s latency_ms=%d", type(error).__name__, (time.perf_counter() - start) * 1000)
            events.put(("error", {"code": "llm_unavailable"}))
            trace.end(error="llm_unavailable")
        except Exception as error:  # the stream must always end with a final or an error event
            log.error("answer failed: %s", type(error).__name__)
            events.put(("error", {"code": "internal"}))
            trace.end(error="internal")
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def body_iter():
        while (item := events.get()) is not None:
            yield _sse(*item)

    return StreamingResponse(body_iter(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/bill/answer")
async def answer_sample_bill(request: Request) -> dict:
    """Explain and recalculate one of the two synthetic sample PDFs in memory.

    Contract: JSON {pdf_base64: string, text?: string, lang?: de|fr|it}. The body is
    bounded before JSON parsing; no multipart spooling, PDF, extracted text or question
    is written to disk or logs. Only the synthetic sample layout reaches the answer pipeline.
    """
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, detail={"code": "json_required"})
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > BILL_BODY_LIMIT:
            raise _bill_error(413, "too_large")
        chunks.append(chunk)
    try:
        payload = json.loads(b"".join(chunks))
        encoded = payload["pdf_base64"]
        if not isinstance(encoded, str):
            raise ValueError("invalid encoded PDF")
        pdf = base64.b64decode(encoded, validate=True)
        question = payload.get("text", "")
        lang = payload.get("lang", "de")
        if not isinstance(question, str) or len(question) > 2000 or lang not in BILL_DEFAULT_QUESTION:
            raise ValueError("invalid question or language")
    # RecursionError: deeply nested JSON ("[[[[..." within the body limit) gave a 500 before CSS-120.
    except (ValueError, KeyError, TypeError, AttributeError, binascii.Error, RecursionError):
        raise _bill_error(422, "invalid_pdf") from None
    try:
        bill = read_sample_bill(pdf)
    except SampleBillError as error:
        raise _bill_error(413 if error.code == "too_large" else 422, error.code) from None
    safe_text = bill.safe_context(lang) + " " + (question.strip() or BILL_DEFAULT_QUESTION[lang])
    start = time.perf_counter()
    try:
        with trace.turn("bill/answer", text="(Muster-PDF) " + (question.strip() or BILL_DEFAULT_QUESTION[lang]), lang=lang):
            record = answer_pipeline.respond(safe_text, lang, calculator_args=bill.calculator_args(),
                                             sample_bill_mode=True)
            trace.end(**trace_final(record, round((time.perf_counter() - start) * 1000)))
    except RouterError as error:
        log.error("bill answer failed: %s latency_ms=%d", type(error).__name__,
                  round((time.perf_counter() - start) * 1000))
        raise HTTPException(502, detail={"code": "llm_unavailable"}) from None
    except Exception as error:  # CSS-121: type only, never the message
        log.error("bill answer failed: %s", type(error).__name__)
        raise HTTPException(500, detail={"code": "internal"}) from None
    log.info("bill answer %s", json.dumps(turn_log(record, round((time.perf_counter() - start) * 1000)),
                                    ensure_ascii=False))
    return record["answer"]


class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    lang: str | None = None  # language of the answer (answer JSON "language") or the UI language


@app.post("/api/tts", response_class=StreamingResponse)
def text_to_speech(body: TtsRequest, request: Request) -> StreamingResponse:
    """Reads a checked answer aloud (CSS-70): streamed WAV, mono 16-bit PCM.

    The widget sends the answer text it got from /api/answer, so only text that passed the
    guardrails is spoken. Numbers are read as words; links are not read. Nothing is stored or
    logged; when the client disconnects, synthesis stops.
    """
    tts: TtsService | None = getattr(request.app.state, "tts", None)
    if tts is None:
        raise _error(503, "tts_unavailable")
    if len(body.text) > tts.settings.max_chars:
        raise _error(413, "too_large")
    language, sentences = tts.prepare(body.text, body.lang)
    if not sentences:
        raise _error(422, "nothing_to_say")

    async def audio():
        yield wav_header(tts.sample_rate)
        synthesis = tts.start(sentences, language)
        try:
            # On client disconnect (stop button, barge-in CSS-64) Starlette cancels this generator.
            # abandon_on_cancel: do not wait for the chunk the model is making right now, run the
            # finally block at once, so synthesis stops and the next request does not queue behind
            # the old answer. cancel() also wakes the abandoned reader thread.
            while (chunk := await anyio.to_thread.run_sync(synthesis.next_chunk, abandon_on_cancel=True)) is not None:
                yield chunk
        except Exception as error:
            log.error("TTS failed: %s", type(error).__name__)  # type only, no text in logs (CSS-121); the stream ends
        finally:
            synthesis.cancel()

    return StreamingResponse(audio(), media_type="audio/wav", headers={
        "Cache-Control": "no-store", "X-Sample-Rate": str(tts.sample_rate), "X-Language": language})
