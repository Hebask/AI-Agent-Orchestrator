from __future__ import annotations

import logging
from typing import TypedDict

from requests import RequestException, Timeout

from app.agents.base import AgentState, BaseAgent, InvalidModelResponse, NextAgent
from app.agents.final_builder import FinalBuilderAgent
from app.agents.intent import IntentAgent
from app.agents.retrieval import RetrievalAgent
from app.agents.safety import SafetyAgent
from app.agents.tool import ToolAgent
from app.core.config import settings
from app.core.db import get_store
from app.core.ollama_client import OllamaError, OllamaTimeoutError

logger = logging.getLogger(__name__)


class WorkflowResult(TypedDict):
    reply: str
    agent_path: list[str]
    confidence: float
    run_id: str


class OrchestrationError(RuntimeError):
    def __init__(self, code: str, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.status_code = status_code


def _public_error(error: Exception) -> OrchestrationError:
    if isinstance(error, OrchestrationError):
        return error
    if isinstance(error, (Timeout, OllamaTimeoutError)):
        return OrchestrationError("model_timeout", 504, "The model did not respond in time.")
    if isinstance(error, InvalidModelResponse):
        return OrchestrationError(
            "invalid_model_response", 502, "The model returned an invalid response."
        )
    if isinstance(error, (RequestException, OllamaError)):
        return OrchestrationError("model_unavailable", 502, "The model service is unavailable.")
    return OrchestrationError("internal_error", 500, "The workflow could not complete.")


class OrchestratorService:
    """Run the selected agents within a bounded workflow."""

    def __init__(self, max_hops: int | None = None) -> None:
        self.max_hops = settings.max_hops if max_hops is None else max_hops
        self.agents: dict[NextAgent, BaseAgent] = {
            "intent": IntentAgent(),
            "retrieval": RetrievalAgent(),
            "tool": ToolAgent(),
            "final": FinalBuilderAgent(),
            "safety": SafetyAgent(),
        }

    def run(self, user_message: str, user_id: str = "default") -> WorkflowResult:
        store = get_store()
        run_id = store.create_run(user_id=user_id, input_text=user_message)
        state: AgentState = {
            "user_id": user_id,
            "input": user_message,
            "agent_path": [],
            "intent": {},
            "retrieval_hits": [],
            "tool_result": None,
            "draft_reply": "",
            "confidence": 0.5,
            "run_id": run_id,
        }
        queue: list[NextAgent] = ["intent"]
        path = state["agent_path"]

        try:
            while queue and len(path) < self.max_hops:
                current = queue.pop(0)
                result = self.agents[current].run(state)
                store.append_run_step(run_id, current, dict(result))
                path.append(current)

                if current == "safety":
                    break

                for next_agent in result.get("next", []):
                    if next_agent in self.agents and next_agent not in queue:
                        queue.append(next_agent)

            if path[-1:] != ["safety"]:
                raise OrchestrationError(
                    "hop_limit", 503, "The workflow could not complete within the hop limit."
                )

            store.finalize_run(run_id, state["draft_reply"], path, state["confidence"])
            return {
                "reply": state["draft_reply"],
                "agent_path": path,
                "confidence": state["confidence"],
                "run_id": run_id,
            }
        except Exception as exc:
            failure = _public_error(exc)
            logger.warning("orchestration failed run_id=%s code=%s", run_id, failure.code)
            try:
                store.fail_run(run_id, path, failure.code)
            except Exception:
                logger.warning("could not record failed run run_id=%s", run_id)
            raise failure from None
