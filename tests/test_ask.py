from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.routes_ask import orchestrator
from app.core.db import get_store
from app.core.ollama_client import OllamaError, OllamaTimeoutError


def test_ask_basic(client: TestClient) -> None:
    response = client.post("/ask", json={"message": "Hello"})
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "reply": "Hello! (mocked)",
        "agent_path": ["intent", "final", "safety"],
        "confidence": 0.9,
        "run_id": body["run_id"],
    }
    run = client.get(f"/runs/{body['run_id']}").json()
    assert run["status"] == "completed"
    assert [step["agent"] for step in run["steps"]] == body["agent_path"]
    assert run["final_reply"] == body["reply"]


def test_blank_ask_is_rejected(client: TestClient) -> None:
    response = client.post("/ask", json={"message": " \t"})
    assert response.status_code == 422


def test_ask_uses_only_selected_users_file_and_calculator(client: TestClient, model) -> None:
    model.responses["intent"] = model.intent(retrieval=True, tools=True)
    model.responses["tool"] = (
        '{"tool_name":"calculator","tool_args":{"expression":"17 * 23"},"confidence":0.9}'
    )
    store = get_store()
    for user, name, content in [
        ("alpha", "orchard.pdf", "The orchard borders the east road."),
        ("beta", "private-orchard.pdf", "The orchard borders the west road."),
    ]:
        file_id = store.create_file(user, name, "application/pdf")
        store.add_chunk(user, file_id, name, 0, content)

    response = client.post("/ask", json={"message": "orchard and 17 * 23", "user_id": "alpha"})

    assert response.status_code == 200
    assert response.json()["agent_path"] == ["intent", "tool", "retrieval", "final", "safety"]
    prompt = model.prompts["final"]
    assert "orchard.pdf: The orchard borders the east road." in prompt
    assert "west road" not in prompt
    assert '"result": 391.0' in prompt


@pytest.mark.parametrize(
    "raw_output",
    [
        "synthetic provider text",
        '["not an object"]',
        '{"reply":{"text":"wrong type"},"confidence":0.8}',
        '{"reply":"content","confidence":"0.8"}',
        '{"reply":"content","confidence":NaN}',
        '{"reply":"content","confidence":1.01}',
        '{"reply":"   ","confidence":0.5}',
    ],
)
def test_invalid_final_output_is_not_returned_or_logged(
    client: TestClient, model, raw_output: str
) -> None:
    model.responses["final"] = raw_output
    response = client.post("/ask", json={"message": "Hello"})

    assert response.status_code == 502
    assert response.json() == {"detail": "The model returned an invalid response."}
    items_response = client.get("/runs/")
    (run,) = items_response.json()["items"]
    assert run["status"] == "failed"
    assert run["error_code"] == "invalid_model_response"
    assert run["agent_path"] == ["intent"]
    assert "synthetic provider text" not in items_response.text
    assert "final_reply" not in run


@pytest.mark.parametrize(
    ("step", "raw_output"),
    [
        (
            "intent",
            '{"intent":"question","needs_retrieval":"true","needs_tools":false,'
            '"notes":"test","confidence":0.8}',
        ),
        ("tool", '{"tool_name":"unknown","tool_args":{},"confidence":0.8}'),
        (
            "tool",
            '{"tool_name":"calculator","tool_args":{"expression":true},"confidence":0.8}',
        ),
    ],
)
def test_routing_rejects_invalid_model_contracts(
    client: TestClient, model, step: str, raw_output: str
) -> None:
    model.responses["intent"] = model.intent(tools=True)
    model.responses[step] = raw_output

    response = client.post("/ask", json={"message": "Hello"})

    assert response.status_code == 502
    assert "final" not in model.prompts


@pytest.mark.parametrize(
    ("error_type", "status", "code"),
    [(OllamaError, 502, "model_unavailable"), (OllamaTimeoutError, 504, "model_timeout")],
)
def test_model_failures_have_safe_run_codes(
    client: TestClient, model, error_type: type[Exception], status: int, code: str
) -> None:
    model.responses["intent"] = error_type("synthetic provider diagnostic")
    response = client.post("/ask", json={"message": "Hello"})
    assert response.status_code == status
    assert "synthetic provider diagnostic" not in response.text
    runs = client.get("/runs/")
    (run,) = runs.json()["items"]
    assert run["status"] == "failed"
    assert run["error_code"] == code
    assert "synthetic provider diagnostic" not in runs.text


def test_workflow_never_exposes_a_draft_that_did_not_reach_safety(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, model
) -> None:
    monkeypatch.setattr(orchestrator, "max_hops", 2)
    model.responses["final"] = '{"reply":"Unreviewed draft content","confidence":0.8}'
    response = client.post("/ask", json={"message": "Hello"})

    assert response.status_code == 503
    runs = client.get("/runs/")
    (run,) = runs.json()["items"]
    assert run["status"] == "failed"
    assert run["error_code"] == "hop_limit"
    assert run["agent_path"] == ["intent", "final"]
    assert "Unreviewed draft content" not in response.text
    assert "Unreviewed draft content" not in runs.text
