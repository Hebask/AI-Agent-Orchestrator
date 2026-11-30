from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.agents.base import AgentResult, AgentState, BaseAgent, Confidence, parse_model_response
from app.core.config import settings
from app.core.ollama_client import OllamaClient
from app.tools.registry import TOOLS


class ToolSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: Literal["calculator", "now", "none"]
    tool_args: dict[Literal["expression"], Annotated[str, Field(min_length=1, max_length=128)]]
    confidence: Confidence


class ToolAgent(BaseAgent):
    name = "tool"

    def __init__(self) -> None:
        self.client = OllamaClient(
            settings.ollama_base_url, settings.ollama_model, timeout=settings.ollama_timeout_sec
        )

    def run(self, state: AgentState) -> AgentResult:
        system = (
            "You are a Tool Selection Agent. Return ONLY valid JSON.\n"
            "Available tools: calculator and now. Use none if no tool fits.\n"
            'Schema: {"tool_name":"calculator|now|none","tool_args":{},"confidence":0.0-1.0}\n'
            'For arithmetic, set tool_args to {"expression":"17 * 23"}.\n'
            "For the current time or no tool, use empty tool_args."
        )
        raw = self.client.chat(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": state["input"]},
            ],
            response_format="json",
        )
        pick = parse_model_response(ToolSelection, raw)

        data: dict[str, Any]
        if pick.tool_name == "none":
            state["tool_result"] = None
            data = {"tool": "none"}
        else:
            args: dict[str, Any] = {key: value for key, value in pick.tool_args.items()}
            result = TOOLS[pick.tool_name](args)
            data = {"tool": pick.tool_name, "args": args, "result": result}
            state["tool_result"] = data

        return AgentResult(
            agent=self.name, status="ok", data=data, confidence=pick.confidence, next=["final"]
        )
