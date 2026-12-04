"""Stand-alone router service (no STT model, starts instantly).

    uv run uvicorn src.router.app:app --port 8001      # demo page: http://localhost:8001/router
"""

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from src.router.api import router_api

app = FastAPI(title="CSS Voicebot: router", version="0.1.0")
app.include_router(router_api)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/router")
