from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_loads_dotenv_and_legacy_aliases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REQUIRE_MONGO", raising=False)
    monkeypatch.delenv("OLLAMA_EMBED_MODEL", raising=False)
    monkeypatch.delenv("MAX_AGENT_HOPS", raising=False)
    monkeypatch.delenv("REFUSE_ON_POLICY", raising=False)
    monkeypatch.delenv("RETRIEVAL_TOP_K", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "REQUIRE_MONGO=false\n"
        "OLLAMA_EMBED_MODEL=fixture-embedding\n"
        "MAX_AGENT_HOPS=5\n"
        "REFUSE_ON_POLICY=false\n"
        "RETRIEVAL_TOP_K=3\n"
        "UNRELATED_SETTING=ignored\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    settings = Settings(mongo_uri=None)

    assert settings.storage_mode == "local_json"
    assert settings.embed_model == "fixture-embedding"
    assert settings.max_hops == 5
    assert settings.refuse_on_policy_violation is False
    assert settings.top_k == 3


def test_constructor_preserves_field_names_and_masks_uri() -> None:
    uri = "mongodb://mongo:27017"
    settings = Settings(
        mongo_uri=uri,
        require_mongo=True,
        max_hops=4,
        top_k=2,
        embed_model="example-embedding",
        refuse_on_policy_violation=False,
    )

    assert settings.storage_mode == "mongo"
    assert settings.mongo_uri is not None
    assert settings.mongo_uri.get_secret_value() == uri
    assert uri not in repr(settings)
    assert uri not in settings.model_dump_json()
    assert settings.max_hops == 4
    assert settings.top_k == 2
    assert settings.embed_model == "example-embedding"
    assert settings.refuse_on_policy_violation is False


def test_validates_chunk_overlap() -> None:
    with pytest.raises(ValidationError, match="CHUNK_OVERLAP must be smaller"):
        Settings(chunk_size=100, chunk_overlap=100)


def test_rejects_invalid_mongo_uri_without_printing_value() -> None:
    invalid_uri = "incorrect-private-config"
    with pytest.raises(ValidationError, match="use a MongoDB connection URI") as error:
        Settings(mongo_uri=invalid_uri)

    assert invalid_uri not in str(error.value)


@pytest.mark.parametrize(
    "url",
    ["file:///tmp/models", "http://", "http://ollama:65536", "http://ollama?model=example"],
)
def test_rejects_invalid_ollama_url(url: str) -> None:
    with pytest.raises(ValidationError, match="use an HTTP"):
        Settings(ollama_base_url=url)


def test_mongo_requirement_stays_visible_without_connection() -> None:
    settings = Settings(mongo_uri=None, require_mongo=True)
    assert settings.storage_mode == "mongo_required_missing_uri"
