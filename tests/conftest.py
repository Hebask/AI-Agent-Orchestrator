from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core import db
from app.core.config import settings
from app.core.ollama_client import OllamaClient


class ScriptedModel:
    def __init__(self) -> None:
        self.responses: dict[str, str | Exception] = {
            "intent": self.intent(),
            "final": '{"reply":"Hello! (mocked)","confidence":0.9}',
        }
        self.prompts: dict[str, str] = {}

    @staticmethod
    def intent(*, retrieval: bool = False, tools: bool = False) -> str:
        return json.dumps(
            {
                "intent": "question",
                "needs_retrieval": retrieval,
                "needs_tools": tools,
                "notes": "synthetic routing fixture",
                "confidence": 0.99,
            }
        )

    def chat(self, messages: list[dict[str, str]]) -> str:
        system = messages[0]["content"]
        if system.startswith("You are an Intent Classification Agent."):
            step = "intent"
        elif system.startswith("You are a Tool Selection Agent."):
            step = "tool"
        elif system.startswith("You are the Final Response Builder."):
            step = "final"
        else:
            raise AssertionError("Unexpected agent prompt")

        self.prompts[step] = messages[1]["content"]
        response = self.responses[step]
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture(autouse=True)
def model(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ScriptedModel:
    monkeypatch.setattr(settings, "require_mongo", False)
    monkeypatch.setattr(settings, "mongo_uri", None)
    monkeypatch.setattr(settings, "enable_embeddings", False)
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    monkeypatch.setattr(db, "_store", None)

    from app.api.routes_ask import orchestrator

    monkeypatch.setattr(orchestrator, "max_hops", 6)
    script = ScriptedModel()

    def fake_chat(self: OllamaClient, messages: list[dict[str, str]], **_options: object) -> str:
        return script.chat(messages)

    def reject_embeds(self: OllamaClient, *_args: object, **_options: object) -> list[float]:
        raise AssertionError("Embeddings must be stubbed by tests that enable them")

    monkeypatch.setattr(OllamaClient, "chat", fake_chat)
    monkeypatch.setattr(OllamaClient, "embeddings", reject_embeds)
    return script


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as api:
        yield api
