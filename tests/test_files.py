from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.core.config import settings
from app.core.db import get_store
from app.services.ingestion_service import extract_pdf_text


def _pdf_bytes(
    text: str = "A synthetic coral reef observation", *, encrypted: bool = False
) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    if text:
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {
                        NameObject("/F1"): DictionaryObject(
                            {
                                NameObject("/Type"): NameObject("/Font"),
                                NameObject("/Subtype"): NameObject("/Type1"),
                                NameObject("/BaseFont"): NameObject("/Helvetica"),
                            }
                        )
                    }
                )
            }
        )
        contents = DecodedStreamObject()
        contents.set_data(f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = contents
    if encrypted:
        writer.encrypt("synthetic-test-only")
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _stored_pdfs() -> list[Path]:
    return list((Path(settings.storage_dir) / "files").glob("*.pdf"))


def test_upload_indexes_pdf_text(client: TestClient) -> None:
    response = client.post(
        "/files/upload",
        params={"user_id": "reef-researcher"},
        files={"file": ("reef.pdf", _pdf_bytes(), "application/pdf")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body == {"ok": True, "file_id": body["file_id"], "filename": "reef.pdf", "chunks": 1}
    results = get_store().search("reef-researcher", "coral")
    assert len(results) == 1
    assert results[0]["file_id"] == body["file_id"]
    assert "coral reef" in results[0]["snippet"]
    assert get_store().search("different-user", "coral") == []
    assert len(_stored_pdfs()) == 1


def test_blank_pdf_is_accepted_without_index_chunks(client: TestClient) -> None:
    response = client.post(
        "/files/upload", files={"file": ("blank.pdf", _pdf_bytes(""), "application/pdf")}
    )

    assert response.status_code == 200
    assert response.json()["chunks"] == 0


@pytest.mark.parametrize("contents", [b"not a PDF", _pdf_bytes(encrypted=True)])
def test_invalid_or_encrypted_pdf_is_removed(client: TestClient, contents: bytes) -> None:
    response = client.post(
        "/files/upload", files={"file": ("rejected.pdf", contents, "application/pdf")}
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "PDF is malformed or encrypted"}
    assert _stored_pdfs() == []
    assert not (Path(settings.storage_dir) / "index.json").exists()


def test_large_file_returns_413_without_saving(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_upload_bytes", 64)
    response = client.post(
        "/files/upload", files={"file": ("reef.pdf", _pdf_bytes(), "application/pdf")}
    )

    assert response.status_code == 413
    assert response.json() == {"detail": "PDF exceeds the configured size limit"}
    assert _stored_pdfs() == []


def test_streamed_multipart_body_is_bounded(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_upload_bytes", 64)
    boundary = "synthetic-boundary"
    start = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="reef.pdf"\r\n\r\n'
    )
    response = client.post(
        "/files/upload",
        content=iter([start.encode(), b"x" * (70 * 1024), f"\r\n--{boundary}--\r\n".encode()]),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    assert response.status_code == 413
    assert response.json() == {"detail": "Upload request is too large"}
    assert _stored_pdfs() == []


def test_batch_reports_rejected_pdf_and_keeps_successful_upload(client: TestClient) -> None:
    response = client.post(
        "/files/upload-multiple",
        files=[
            ("files", ("reef.pdf", _pdf_bytes(), "application/pdf")),
            ("files", ("rejected.pdf", b"not a PDF", "application/pdf")),
        ],
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert [item["filename"] for item in body["items"]] == ["reef.pdf"]
    assert body["errors"] == [
        {"ok": False, "filename": "rejected.pdf", "error": "PDF is malformed or encrypted"}
    ]
    assert len(_stored_pdfs()) == 1


def test_batch_file_cap_rejects_entire_batch(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_batch_files", 1)
    response = client.post(
        "/files/upload-multiple",
        files=[
            ("files", ("one.pdf", _pdf_bytes(), "application/pdf")),
            ("files", ("two.pdf", _pdf_bytes(), "application/pdf")),
        ],
    )

    assert response.status_code == 413
    assert response.json() == {"detail": "Too many PDFs in one batch"}
    assert _stored_pdfs() == []


def test_index_write_failure_rolls_back_file_and_chunks(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "chunk_size", 200)
    monkeypatch.setattr(settings, "chunk_overlap", 0)
    store = get_store()
    add_chunk = store.add_chunk

    def fail_after_first_chunk(
        *,
        user_id: str,
        file_id: str,
        filename: str,
        chunk_index: int,
        content: str,
        embedding: list[float] | None,
    ) -> None:
        if chunk_index == 0:
            add_chunk(user_id, file_id, filename, chunk_index, content, embedding)
        else:
            raise OSError("internal disk diagnostic")

    monkeypatch.setattr(store, "add_chunk", fail_after_first_chunk)
    response = client.post(
        "/files/upload", files={"file": ("reef.pdf", _pdf_bytes("coral " * 55), "application/pdf")}
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "PDF ingestion is unavailable"}
    assert _stored_pdfs() == []
    index = Path(settings.storage_dir) / "index.json"
    assert json.loads(index.read_text()) == {"files": [], "chunks": []}


def test_text_extraction_enforces_character_cap(tmp_path: Path) -> None:
    file_path = tmp_path / "reef.pdf"
    file_path.write_bytes(_pdf_bytes())

    assert extract_pdf_text(str(file_path), max_chars=11) == "A synthetic"
