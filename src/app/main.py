from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from app.api.routes_ask import router as ask_router
from app.api.routes_files import router as files_router
from app.api.routes_runs import router as runs_router
from app.core.config import StorageMode, settings
from app.core.rate_limit import RequestRateLimit

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info(
        "%s",
        json.dumps({"event": "orchestrator_started", "storage": settings.storage_mode}),
    )
    yield


app = FastAPI(title="AI Agent Orchestrator (Ollama)", lifespan=lifespan)
app.add_middleware(
    RequestRateLimit,
    paths={"/ask", "/files/upload", "/files/upload-multiple"},
    requests_per_window=settings.rate_limit_requests,
    window_seconds=settings.rate_limit_window_sec,
)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    ollama_model: str
    storage: StorageMode
    require_mongo: bool
    max_hops: int


@app.get("/health")
def health() -> HealthResponse:
    """Report liveness and a safe configuration snapshot without probing dependencies."""
    return HealthResponse(
        ollama_model=settings.ollama_model,
        storage=settings.storage_mode,
        require_mongo=settings.require_mongo,
        max_hops=settings.max_hops,
    )


app.include_router(ask_router)
app.include_router(files_router)
app.include_router(runs_router)
