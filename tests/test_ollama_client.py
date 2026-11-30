from unittest.mock import Mock

import pytest
import requests

from app.core import ollama_client
from app.core.ollama_client import OllamaClient, OllamaError, OllamaTimeoutError


@pytest.fixture(autouse=True)
def model():
    """Exercise the actual model adapter with its HTTP transport stubbed below."""


def test_provider_body_is_not_returned_on_failure(monkeypatch):
    response = Mock()
    response.raise_for_status.side_effect = requests.HTTPError("synthetic provider detail")
    monkeypatch.setattr(ollama_client.requests, "post", Mock(return_value=response))
    client = OllamaClient("http://127.0.0.1:11434", "fixture-model")

    with pytest.raises(OllamaError, match=r"^Ollama request failed\.$"):
        client.chat([], max_retries=0)


def test_chat_retries_a_timeout_with_a_fixed_budget(monkeypatch):
    post = Mock(side_effect=requests.Timeout("synthetic provider detail"))
    sleep = Mock()
    monkeypatch.setattr(ollama_client.requests, "post", post)
    monkeypatch.setattr(ollama_client.time, "sleep", sleep)
    client = OllamaClient("http://127.0.0.1:11434", "fixture-model", timeout=2)

    with pytest.raises(OllamaTimeoutError, match=r"^Ollama request timed out\.$"):
        client.chat([], max_retries=1)

    assert post.call_count == 2
    assert post.call_args.kwargs["timeout"] == 2
    sleep.assert_called_once_with(0.3)


def test_ollama_chat_accepts_a_valid_response(monkeypatch):
    response = Mock()
    response.json.return_value = {"message": {"content": "{}"}}
    monkeypatch.setattr(ollama_client.requests, "post", Mock(return_value=response))

    assert OllamaClient("http://localhost", "fixture").chat([]) == "{}"


@pytest.mark.parametrize("embedding", [[], [True], [float("inf")], ["0.2"]])
def test_invalid_embeddings_fail_with_a_controlled_error(monkeypatch, embedding):
    response = Mock()
    response.json.return_value = {"embedding": embedding}
    monkeypatch.setattr(ollama_client.requests, "post", Mock(return_value=response))

    with pytest.raises(OllamaError, match="invalid embedding"):
        OllamaClient("http://localhost", "fixture").embeddings("example")
