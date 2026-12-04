"""HTTP endpoint of the router, a plain FastAPI `APIRouter`.

Mount into the main app with two lines:

    from src.router.api import router_api
    app.include_router(router_api)

or run it alone:  uv run uvicorn src.router.app:app --port 8001

POST /api/route    {"text": "...", "history": [{"role": "user|assistant", "content": "..."}], "explain": false}
                   -> {label, raw_label, probabilities, confidence, margin, abstain, reason, model,
                       latency_ms, thresholds, explanation}
GET  /api/route/info   labels, model, thresholds (no secrets)
GET  /router           small demo page that only calls the endpoint above
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.router.config import RouterConfig
from src.router.core import LABELS, route
from src.router.errors import RouterError

STATIC = Path(__file__).parent / "static"

router_api = APIRouter()
# Tests (and the main app, if it wants) can replace these.
state: dict[str, object] = {"config": None, "transport": None}


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class RouteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    history: list[Turn] = Field(default_factory=list, max_length=40)
    explain: bool | None = Field(default=None, description="One-sentence reason (extra call). Default: ROUTER_EXPLAIN")


def _config() -> RouterConfig:
    return state["config"] or RouterConfig.from_env()  # type: ignore[return-value]


@router_api.post("/api/route")
def post_route(body: RouteRequest) -> dict:
    if not body.text.strip():
        raise HTTPException(422, detail={"code": "empty_text", "message": "text must not be empty"})
    try:
        result = route(
            body.text,
            [turn.model_dump() for turn in body.history],
            config=_config(),
            transport=state["transport"],  # type: ignore[arg-type]
            explain=body.explain,
        )
    except RouterError as error:
        raise HTTPException(502, detail={"code": "router_unavailable", "message": str(error)}) from error
    return result.to_dict()


@router_api.get("/api/route/info")
def info() -> dict:
    try:
        config = _config()
    except RouterError as error:
        raise HTTPException(503, detail={"code": "router_not_configured", "message": str(error)}) from error
    return {
        "labels": list(LABELS),
        "model": config.model,
        "min_confidence": config.min_confidence,
        "min_margin": config.min_margin,
        "key_configured": bool(config.api_key),
    }


@router_api.get("/router", include_in_schema=False)
def demo_page() -> FileResponse:
    return FileResponse(STATIC / "demo.html")
