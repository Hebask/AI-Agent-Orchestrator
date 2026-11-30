from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.agents.base import Confidence
from app.services.chat_service import append_message
from app.services.orchestrator_service import (
    OrchestrationError,
    OrchestratorService,
    WorkflowResult,
)

router = APIRouter(tags=["chat"])
orchestrator = OrchestratorService()


class AskRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    user_id: str = Field(default="default", max_length=128)

    @field_validator("message")
    @classmethod
    def reject_blank_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message must contain non-whitespace characters.")
        return value


class AskResponse(BaseModel):
    reply: str
    agent_path: list[str]
    confidence: Confidence
    run_id: str


class AskError(BaseModel):
    detail: str


@router.post(
    "/ask",
    response_model=AskResponse,
    responses={
        502: {"model": AskError, "description": "Invalid or unavailable model response"},
        503: {"model": AskError, "description": "Workflow hop limit reached"},
        504: {"model": AskError, "description": "Model request timed out"},
    },
)
def ask(req: AskRequest) -> WorkflowResult:
    append_message(req.user_id, "user", req.message)
    try:
        result = orchestrator.run(req.message, user_id=req.user_id)
    except OrchestrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None

    append_message(
        req.user_id,
        "assistant",
        result["reply"],
        meta={
            "agent_path": result["agent_path"],
            "confidence": result["confidence"],
            "run_id": result["run_id"],
        },
    )
    return result
