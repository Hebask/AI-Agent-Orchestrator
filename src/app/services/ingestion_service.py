from __future__ import annotations

import logging
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PyPdfError
from requests import RequestException

from app.core.config import settings
from app.core.db import get_store
from app.core.ollama_client import OllamaClient, OllamaError

logger = logging.getLogger(__name__)


class InvalidPDF(ValueError):
    """The upload could not be processed as a readable PDF."""


def extract_pdf_text(
    file_path: str, max_pages: int | None = None, max_chars: int | None = None
) -> str:
    """Extract bounded text. Image-only PDFs have no extractable text."""

    try:
        with open(file_path, "rb") as source:
            if source.read(5) != b"%PDF-":
                raise InvalidPDF("Missing PDF header")
            source.seek(0)
            reader = PdfReader(source)
            if reader.is_encrypted:
                raise InvalidPDF("Encrypted PDF")

            pages: list[str] = []
            stored_chars = 0
            page_limit = len(reader.pages)
            if max_pages is not None:
                page_limit = min(page_limit, max_pages)
            for page_index in range(page_limit):
                text = (reader.pages[page_index].extract_text() or "").replace("\x00", " ")
                if max_chars is not None:
                    remaining = max_chars - stored_chars
                    text = text[:remaining]
                pages.append(text)
                stored_chars += len(text) + 1
                if max_chars is not None and stored_chars >= max_chars:
                    break
            return "\n".join(pages).strip()
    except (PyPdfError, ValueError, IndexError, TypeError, KeyError, RecursionError) as exc:
        raise InvalidPDF("Invalid PDF structure") from exc


def chunk_text(
    text: str, chunk_size: int = 1200, overlap: int = 200, max_chunks: int = 500
) -> list[str]:
    """Split text into overlapping chunks and enforce a total chunk cap."""

    if not text or max_chunks <= 0:
        return []
    chunk_size = max(200, int(chunk_size))
    overlap = max(0, min(int(overlap), chunk_size - 1))

    chunks: list[str] = []
    for start in range(0, len(text), chunk_size - overlap):
        chunk = text[start : start + chunk_size].strip()
        if chunk:
            chunks.append(chunk)
        if len(chunks) >= max_chunks:
            break
    return chunks


def ingest_pdf(
    *,
    user_id: str,
    file_path: str,
    filename: str,
    content_type: str,
    compute_embeddings: bool | None = None,
) -> dict[str, Any]:
    """Extract a PDF before creating its file metadata and index entries."""

    if compute_embeddings is None:
        compute_embeddings = settings.enable_embeddings
    text = extract_pdf_text(
        file_path, max_pages=settings.max_pdf_pages, max_chars=settings.max_pdf_text_chars
    )
    chunks = chunk_text(
        text,
        chunk_size=settings.chunk_size,
        overlap=settings.chunk_overlap,
        max_chunks=settings.max_pdf_chunks,
    )
    client = None
    if chunks and compute_embeddings:
        client = OllamaClient(
            settings.ollama_base_url, settings.embed_model, timeout=settings.ollama_timeout_sec
        )

    store = get_store()
    file_id = store.create_file(user_id=user_id, filename=filename, content_type=content_type)
    try:
        for idx, chunk in enumerate(chunks):
            embedding = None
            if client is not None:
                try:
                    embedding = client.embeddings(chunk[:2000], model=settings.embed_model)
                except (OllamaError, RequestException, ValueError, TypeError):
                    logger.warning("event=pdf_embedding_unavailable")
                    client = None

            store.add_chunk(
                user_id=user_id,
                file_id=file_id,
                filename=filename,
                chunk_index=idx,
                content=chunk,
                embedding=embedding,
            )
    except Exception:
        try:
            store.delete_file(user_id=user_id, file_id=file_id)
        except Exception as cleanup_error:
            logger.warning(
                "event=pdf_index_cleanup_failed error_type=%s", type(cleanup_error).__name__
            )
        raise

    return {"ok": True, "file_id": file_id, "filename": filename, "chunks": len(chunks)}
