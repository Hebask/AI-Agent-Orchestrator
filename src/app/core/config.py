from __future__ import annotations

from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

StorageMode = Literal["mongo", "local_json", "mongo_required_missing_uri"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
        populate_by_name=True,
    )

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = Field(default="qwen2.5:7b", min_length=1)
    ollama_timeout_sec: int = Field(default=60, ge=1, le=300)
    embed_model: str = Field(
        default="nomic-embed-text", min_length=1, validation_alias="OLLAMA_EMBED_MODEL"
    )
    enable_embeddings: bool = True

    storage_dir: str = Field(default_factory=lambda: str(Path.cwd() / "storage"), min_length=1)
    max_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1, le=100 * 1024 * 1024)
    max_batch_files: int = Field(default=10, ge=1, le=20)
    rate_limit_requests: int = Field(default=30, ge=1, le=1000)
    rate_limit_window_sec: int = Field(default=60, ge=1, le=3600)
    max_pdf_pages: int = Field(default=200, ge=1, le=1000)
    max_pdf_text_chars: int = Field(default=2_000_000, ge=1, le=10_000_000)
    max_pdf_chunks: int = Field(default=800, ge=1, le=2000)
    chunk_size: int = Field(default=1200, ge=1, le=20_000)
    chunk_overlap: int = Field(default=200, ge=0)

    mongo_uri: SecretStr | None = None
    mongo_db: str = Field(default="ai_orchestrator", min_length=1)
    require_mongo: bool = True

    max_hops: int = Field(default=6, ge=1, le=20, validation_alias="MAX_AGENT_HOPS")
    top_k: int = Field(default=5, ge=1, le=50, validation_alias="RETRIEVAL_TOP_K")
    refuse_on_policy_violation: bool = Field(default=True, validation_alias="REFUSE_ON_POLICY")

    @field_validator("ollama_base_url")
    @classmethod
    def validate_ollama_url(cls, value: str) -> str:
        try:
            url = urlsplit(value)
            valid = (
                url.scheme in {"http", "https"}
                and url.hostname
                and url.username is None
                and not url.query
                and not url.fragment
            )
            # Accessing .port validates its numeric range.
            _ = url.port
        except ValueError:
            valid = False

        if not valid:
            raise ValueError("use an HTTP(S) Ollama base URL with a host and no credentials")
        return value

    @field_validator("mongo_uri")
    @classmethod
    def validate_mongo_uri(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        uri = value.get_secret_value()
        if not uri:
            return None
        if not uri.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError("use a MongoDB connection URI")
        return value

    @model_validator(mode="after")
    def validate_chunk_window(self) -> Self:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        return self

    @property
    def storage_mode(self) -> StorageMode:
        if self.mongo_uri:
            return "mongo"
        if self.require_mongo:
            return "mongo_required_missing_uri"
        return "local_json"


settings = Settings()
