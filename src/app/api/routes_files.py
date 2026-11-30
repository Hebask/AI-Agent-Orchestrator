from __future__ import annotations

import logging
from collections.abc import Callable, Coroutine
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.routing import APIRoute
from pydantic import BaseModel
from starlette.responses import Response
from starlette.types import Message

from app.core.config import settings
from app.services.ingestion_service import InvalidPDF, ingest_pdf

logger = logging.getLogger(__name__)
_READ_CHUNK_BYTES = 1024 * 1024
_MULTIPART_OVERHEAD_BYTES = 64 * 1024
UserId = Annotated[str, Query(min_length=1, max_length=128)]


class UploadRoute(APIRoute):
    """Bound the request body before the multipart parser spools it to disk."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def bounded_upload(request: Request) -> Response:
            max_files = settings.max_batch_files if self.name == "upload_multiple" else 1
            max_body_bytes = max_files * (settings.max_upload_bytes + _MULTIPART_OVERHEAD_BYTES)
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    declared_size = int(content_length)
                except ValueError as exc:
                    raise HTTPException(400, detail="Invalid Content-Length") from exc
                if declared_size < 0:
                    raise HTTPException(400, detail="Invalid Content-Length")
                if declared_size > max_body_bytes:
                    raise HTTPException(413, detail="Upload request is too large")

            received_bytes = 0

            async def receive() -> Message:
                nonlocal received_bytes
                message = await request.receive()
                if message["type"] == "http.request":
                    received_bytes += len(message.get("body", b""))
                    if received_bytes > max_body_bytes:
                        raise HTTPException(413, detail="Upload request is too large")
                return message

            return await handle(Request(request.scope, receive))

        return bounded_upload


router = APIRouter(prefix="/files", tags=["files"], route_class=UploadRoute)


class UploadResponse(BaseModel):
    ok: bool
    file_id: str
    filename: str
    chunks: int


class UploadErrorItem(BaseModel):
    ok: bool
    filename: str
    error: str


class UploadMultipleResponse(BaseModel):
    ok: bool
    items: list[UploadResponse]
    errors: list[UploadErrorItem]


def _process_upload(user_id: str, upload: UploadFile) -> UploadResponse:
    filename = upload.filename
    if not filename or len(filename) > 255 or not filename.isprintable():
        raise HTTPException(400, detail="Missing or invalid filename")
    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(400, detail="Only PDF files are supported")
    if upload.size is not None and upload.size > settings.max_upload_bytes:
        raise HTTPException(413, detail="PDF exceeds the configured size limit")

    files_dir = Path(settings.storage_dir) / "files"
    saved_path: Path | None = None
    completed = False
    try:
        files_dir.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=files_dir, suffix=".pdf", delete=False) as target:
            saved_path = Path(target.name)
            total_bytes = 0
            while chunk := upload.file.read(_READ_CHUNK_BYTES):
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise HTTPException(413, detail="PDF exceeds the configured size limit")
                target.write(chunk)

        result = ingest_pdf(
            user_id=user_id,
            file_path=str(saved_path),
            filename=filename,
            content_type="application/pdf",
        )
        completed = True
        return UploadResponse(**result)
    except InvalidPDF as exc:
        raise HTTPException(400, detail="PDF is malformed or encrypted") from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("event=pdf_ingestion_failed error_type=%s", type(exc).__name__)
        raise HTTPException(503, detail="PDF ingestion is unavailable") from exc
    finally:
        if saved_path is not None and not completed:
            try:
                saved_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("event=pdf_cleanup_failed error_type=%s", type(exc).__name__)


@router.post("/upload", response_model=UploadResponse)
def upload_file(file: Annotated[UploadFile, File()], user_id: UserId = "default") -> UploadResponse:
    return _process_upload(user_id, file)


@router.post("/upload-multiple", response_model=UploadMultipleResponse)
def upload_multiple(
    files: Annotated[list[UploadFile], File()], user_id: UserId = "default"
) -> UploadMultipleResponse:
    if not files:
        raise HTTPException(400, detail="No files provided")
    if len(files) > settings.max_batch_files:
        raise HTTPException(413, detail="Too many PDFs in one batch")

    items: list[UploadResponse] = []
    errors: list[UploadErrorItem] = []
    for upload in files:
        try:
            items.append(_process_upload(user_id, upload))
        except HTTPException as exc:
            errors.append(
                UploadErrorItem(
                    ok=False,
                    filename=upload.filename or "unknown",
                    error=str(exc.detail),
                )
            )

    return UploadMultipleResponse(ok=not errors, items=items, errors=errors)
