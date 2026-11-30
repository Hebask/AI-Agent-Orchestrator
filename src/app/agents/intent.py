from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.agents.base import (
    AgentResult,
    AgentState,
    BaseAgent,
    Confidence,
    NextAgent,
    parse_model_response,
)
from app.core.config import settings
from app.core.ollama_client import OllamaClient


class IntentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Literal["question", "action", "lookup", "chat"]
    needs_retrieval: bool
    needs_tools: bool
    notes: str = Field(max_length=500)
    confidence: Confidence


class IntentAgent(BaseAgent):
    name = "intent"

    def __init__(self) -> None:
        self.client = OllamaClient(
            settings.ollama_base_url, settings.ollama_model, timeout=settings.ollama_timeout_sec
        )

    def run(self, state: AgentState) -> AgentResult:
        system_prompt = (
            "You are an Intent Classification Agent. Return ONLY valid JSON.\n"
            "Decide whether to call retrieval, tool, or go straight to final.\n\n"
            "Set needs_tools for calculations or the current time.\n"
            "Set needs_retrieval for questions about uploaded files or past chat history.\n\n"
            'Schema: {"intent":"question|action|lookup|chat","needs_retrieval":true|false,'
            '"needs_tools":true|false,"notes":"short reason","confidence":0.0-1.0}'
        )
        raw = self.client.chat(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": state["input"]},
            ],
            response_format="json",
        )
        response = parse_model_response(IntentResponse, raw)
        data = response.model_dump()
        state["intent"] = data

        next_agents: list[NextAgent] = []
        if response.needs_tools:
            next_agents.append("tool")
        if response.needs_retrieval:
            next_agents.append("retrieval")

        return AgentResult(
            agent=self.name,
            status="ok",
            data=data,
            confidence=response.confidence,
            next=next_agents or ["final"],
        )
