from __future__ import annotations

import math
import time
from typing import Any

import requests


class OllamaError(RuntimeError):
    """The model provider failed or returned an invalid response."""


class OllamaTimeoutError(OllamaError):
    """A model provider request timed out."""


class OllamaClient:
    def __init__(self, base_url: str, model: str, timeout: int = 60):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = requests.post(f"{self.base_url}{path}", json=payload, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
        except requests.Timeout:
            raise OllamaTimeoutError("Ollama request timed out.") from None
        except (requests.RequestException, ValueError):
            raise OllamaError("Ollama request failed.") from None
        if not isinstance(data, dict):
            raise OllamaError("Ollama returned an invalid response.")
        return data

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        response_format: str | None = "json",
        temperature: float = 0.2,
        max_retries: int = 2,
    ) -> str:
        if max_retries < 0:
            raise ValueError("max_retries must be nonnegative")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if response_format:
            payload["format"] = response_format

        data = self._post_chat(payload, max_retries)
        message = data.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise OllamaError("Ollama returned an empty or invalid chat response.")
        return content

    def _post_chat(self, payload: dict[str, Any], max_retries: int) -> dict[str, Any]:
        for attempt in range(max_retries):
            try:
                return self._post("/api/chat", payload)
            except OllamaError:
                time.sleep(0.3 * (attempt + 1))
        return self._post("/api/chat", payload)

    def embeddings(self, text: str, *, model: str | None = None) -> list[float]:
        data = self._post("/api/embeddings", {"model": model or self.model, "prompt": text})
        embedding = data.get("embedding")
        if not isinstance(embedding, list) or not embedding:
            raise OllamaError("Ollama returned an invalid embedding.")
        if not all(type(item) in (int, float) and math.isfinite(item) for item in embedding):
            raise OllamaError("Ollama returned an invalid embedding.")
        return [float(item) for item in embedding]
