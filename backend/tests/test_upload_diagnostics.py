import io
import logging
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ml import retriever
from app.models import Document, User
from app.services import document_service
from tests.conftest import FakeEmbedder, auth_headers_for
from tests.pdf_factory import make_pdf


def _assert_diagnostic(caplog, stage: str, exception_type: str) -> None:  # type: ignore[no-untyped-def]
    record = next(
        entry for entry in caplog.records if f"stage={stage}" in entry.getMessage()
    )
    assert f"exception_type={exception_type}" in record.getMessage()
    assert record.exc_info is not None


def test_vector_store_initialization_failure_is_logged(monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    class BrokenVectorStore:
        def __init__(self, *_args, **_kwargs) -> None:
            raise OSError("read-only storage")

    monkeypatch.setattr(retriever, "VectorStore", BrokenVectorStore)
    retriever.get_vector_store.cache_clear()
    try:
        with caplog.at_level(logging.ERROR):
            with pytest.raises(OSError, match="read-only storage"):
                retriever.get_vector_store()
    finally:
        retriever.get_vector_store.cache_clear()

    _assert_diagnostic(caplog, "chroma_vector_store_initialization", "OSError")


def test_upload_temp_directory_failure_is_logged(monkeypatch, tmp_path, caplog) -> None:  # type: ignore[no-untyped-def]
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    temp_dir = settings.temp_upload_dir
    original_mkdir = Path.mkdir

    def fail_temp_dir(path: Path, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
        if path == temp_dir:
            raise PermissionError("directory is not writable")
        original_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fail_temp_dir)
    with caplog.at_level(logging.ERROR):
        with pytest.raises(PermissionError, match="not writable"):
            document_service._new_temp_path(settings)

    _assert_diagnostic(caplog, "upload_temp_directory_creation", "PermissionError")


def test_upload_temp_file_failure_is_logged(monkeypatch, tmp_path, caplog) -> None:  # type: ignore[no-untyped-def]
    import builtins

    destination = tmp_path / "upload.pdf.part"
    original_open = builtins.open

    def fail_destination(path, *args, **kwargs):  # type: ignore[no-untyped-def]
        if path == destination:
            raise PermissionError("file is not writable")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fail_destination)
    with caplog.at_level(logging.ERROR):
        with pytest.raises(PermissionError, match="not writable"):
            document_service._copy_with_limit(io.BytesIO(b"%PDF-test"), destination, 1024)

    _assert_diagnostic(caplog, "upload_temp_file_write", "PermissionError")


def test_initial_document_commit_failure_is_logged(
    client, db_session: Session, vector_store, caplog, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    auth_headers = auth_headers_for(client, "diagnostics@example.com")
    user_id = client.get("/api/auth/me", headers=auth_headers).json()["id"]
    user = db_session.scalar(select(User).where(User.id == user_id))
    assert user is not None
    original_commit = Session.commit

    def fail_document_commit(session: Session) -> None:
        if any(isinstance(item, Document) for item in session.new):
            raise RuntimeError("test database write failure")
        original_commit(session)

    monkeypatch.setattr(Session, "commit", fail_document_commit)
    pdf_content = "PDF_CONTENT_MUST_NOT_BE_LOGGED"
    with caplog.at_level(logging.ERROR):
        with pytest.raises(RuntimeError, match="test database write failure"):
            document_service.ingest_pdf(
                db_session,
                user=user,
                filename="diagnostic.pdf",
                content_type="application/pdf",
                stream=io.BytesIO(make_pdf([pdf_content])),
                embedder=FakeEmbedder(),
                vector_store=vector_store,
            )

    _assert_diagnostic(caplog, "initial_document_commit", "RuntimeError")
    assert pdf_content not in caplog.text
