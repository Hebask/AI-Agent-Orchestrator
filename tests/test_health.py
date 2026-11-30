import json
import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import settings


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "ollama_model": settings.ollama_model,
        "storage": "local_json",
        "require_mongo": False,
        "max_hops": settings.max_hops,
    }


def test_health_uses_configuration_without_exposing_or_probing_mongo(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    uri = "mongodb://mongo:27017"
    monkeypatch.setattr(settings, "mongo_uri", SecretStr(uri))
    monkeypatch.setattr(settings, "require_mongo", True)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["storage"] == "mongo"
    assert response.json()["require_mongo"] is True
    assert uri not in response.text


def test_startup_log_contains_only_operational_fields(caplog: pytest.LogCaptureFixture) -> None:
    from app.main import app

    with caplog.at_level(logging.INFO, logger="uvicorn.error"), TestClient(app):
        pass

    assert [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "uvicorn.error"
    ] == [{"event": "orchestrator_started", "storage": "local_json"}]
