from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Annotated, Any, Literal, TypedDict, TypeVar

from pydantic import BaseModel, Field, ValidationError

NextAgent = Literal["intent", "retrieval", "tool", "final", "safety", "stop"]
Confidence = Annotated[float, Field(strict=True, ge=0.0, le=1.0, allow_inf_nan=False)]
ResponseModel = TypeVar("ResponseModel", bound=BaseModel)


class InvalidModelResponse(ValueError):
    """The model output did not satisfy the expected response schema."""


def parse_model_response(response_model: type[ResponseModel], raw: str) -> ResponseModel:
    try:
        return response_model.model_validate_json(raw, strict=True)
    except ValidationError:
        raise InvalidModelResponse("Unexpected model response.") from None


class AgentResult(TypedDict, total=False):
    agent: str
    status: Literal["ok", "error"]
    data: dict[str, Any]
    confidence: float
    next: list[NextAgent]
    error: str


class AgentState(TypedDict):
    user_id: str
    input: str
    agent_path: list[str]
    intent: dict[str, Any]
    retrieval_hits: list[dict[str, Any]]
    tool_result: dict[str, Any] | None
    draft_reply: str
    confidence: float
    run_id: str


class BaseAgent(ABC):
    name: str

    @abstractmethod
    def run(self, state: AgentState) -> AgentResult:
        raise NotImplementedError
