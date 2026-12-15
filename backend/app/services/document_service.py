"""Document ingestion and deletion.

Upload pipeline:
  validate metadata -> stream to a UUID-named temp file (size-capped, signature-checked)
  -> parse with pypdf -> DELETE the temp file -> chunk -> embed -> store in Chroma + SQLite.

Consistency between SQLite and Chroma (no shared transaction):
  * upload: if anything fails after the row exists, vectors are removed and the row is
    marked `failed` (never left half-stored).
  * delete: vectors are removed FIRST, rows second. A failure in between leaves a document
    that can simply be deleted again, instead of orphan vectors nobody can reach.
"""

import logging
import time
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.exceptions import (
    DocumentNotFoundError,
    DocumentQuotaExceededError,
    FileTooLargeError,
    InvalidPdfError,
    ProcessingFailedError,
    UnsupportedFileTypeError,
)
from app.ml.embeddings import Embedder
from app.ml.retriever import ChunkRecord, VectorStore
from app.models import Document, DocumentChunk, DocumentStatus, User, new_id
from app.utils.chunker import chunk_pages
from app.utils.file_validation import has_pdf_signature, validate_upload_metadata
from app.utils.pdf_parser import parse_pdf

# Logging policy: ids and counts only. Never filenames, document text, or questions.
logger = logging.getLogger(__name__)

_READ_BLOCK = 64 * 1024
STALE_TEMP_SECONDS = 3600


# ----------------------------- temp files -----------------------------


def _new_temp_path(settings: Settings) -> Path:
    """UUID-based name: the client's filename never touches the filesystem."""
    try:
        settings.temp_upload_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.exception(
            "Document upload failed: stage=upload_temp_directory_creation exception_type=%s",
            type(exc).__name__,
        )
        raise
    return settings.temp_upload_dir / f"{new_id()}.pdf.part"


def _copy_with_limit(stream: BinaryIO, destination: Path, max_bytes: int) -> int:
    """Copy the upload to disk while enforcing the size limit and the %PDF- signature."""
    total = 0
    first_block = True
    try:
        with open(destination, "xb") as out:  # "x": fail instead of overwriting an existing file
            while block := stream.read(_READ_BLOCK):
                if first_block:
                    if not has_pdf_signature(block):
                        raise UnsupportedFileTypeError("The file content is not a PDF")
                    first_block = False
                total += len(block)
                if total > max_bytes:
                    raise FileTooLargeError(f"File is too large (maximum is {max_bytes // (1024 * 1024)} MB)")
                out.write(block)
    except OSError as exc:
        logger.exception(
            "Document upload failed: stage=upload_temp_file_write exception_type=%s",
            type(exc).__name__,
        )
        raise
    if total == 0:
        raise InvalidPdfError("The uploaded file is empty")
    return total


def cleanup_stale_temp_files(max_age_seconds: int = STALE_TEMP_SECONDS) -> int:
    """Remove temp files left behind by a crash. Run at startup."""
    temp_dir = get_settings().temp_upload_dir
    if not temp_dir.exists():
        return 0
    removed = 0
    cutoff = time.time() - max_age_seconds
    for path in temp_dir.glob("*.part"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError:
            continue
    return removed


# ----------------------------- queries -----------------------------


def list_documents(db: Session, user: User) -> list[Document]:
    return list(
        db.scalars(
            select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())
        )
    )


def get_owned_document(db: Session, user: User, document_id: str) -> Document:
    """404 for both 'does not exist' and 'belongs to someone else'."""
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user.id)
    )
    if document is None:
        raise DocumentNotFoundError()
    return document


# ----------------------------- ingest -----------------------------


def ingest_pdf(
    db: Session,
    *,
    user: User,
    filename: str | None,
    content_type: str | None,
    stream: BinaryIO,
    embedder: Embedder,
    vector_store: VectorStore,
) -> Document:
    settings = get_settings()

    document_count = db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user.id))
    if (document_count or 0) >= settings.max_documents_per_user:
        raise DocumentQuotaExceededError()

    safe_name = validate_upload_metadata(filename, content_type)

    temp_path = _new_temp_path(settings)
    try:
        size = _copy_with_limit(stream, temp_path, settings.max_upload_bytes)
        parsed = parse_pdf(
            temp_path, max_pages=settings.max_pdf_pages, max_chars=settings.max_extracted_chars
        )
    finally:
        temp_path.unlink(missing_ok=True)  # always, success or failure

    chunks = chunk_pages(parsed.pages, settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        raise InvalidPdfError("The PDF has no usable text")

    document = Document(
        id=new_id(),
        user_id=user.id,
        filename=safe_name,
        file_size_bytes=size,
        page_count=parsed.page_count,
        status=DocumentStatus.PROCESSING.value,
    )
    db.add(document)
    try:
        db.commit()
    except Exception as exc:
        logger.exception(
            "Document upload failed: stage=initial_document_commit exception_type=%s",
            type(exc).__name__,
        )
        raise
    document_id, user_id = document.id, user.id  # plain strings: safe to use after a rollback

    try:
        embeddings = embedder.embed([c.text for c in chunks])
        if len(embeddings) != len(chunks):
            raise RuntimeError("embedder returned a wrong number of vectors")

        records = [
            ChunkRecord(
                vector_id=f"{document_id}:{c.chunk_index}",
                text=c.text,
                page_number=c.page_number,
                chunk_index=c.chunk_index,
            )
            for c in chunks
        ]
        vector_store.add_chunks(
            user_id=user_id,
            document_id=document_id,
            document_name=safe_name,
            chunks=records,
            embeddings=embeddings,
        )
        db.add_all(
            DocumentChunk(
                document_id=document_id,
                user_id=user_id,
                chunk_index=r.chunk_index,
                page_number=r.page_number,
                content=r.text,
                vector_id=r.vector_id,
            )
            for r in records
        )
        document.chunk_count = len(records)
        document.status = DocumentStatus.READY.value
        db.commit()
    except Exception as exc:
        logger.exception("Ingestion failed: document_id=%s (%s)", document_id, type(exc).__name__)
        db.rollback()
        _remove_vectors_quietly(vector_store, user_id, document_id)
        _mark_failed(db, document_id)
        raise ProcessingFailedError() from exc

    logger.info(
        "Document ready: document_id=%s user_id=%s pages=%d chunks=%d",
        document.id, user.id, document.page_count, document.chunk_count,
    )
    return document


def _remove_vectors_quietly(vector_store: VectorStore, user_id: str, document_id: str) -> None:
    try:
        vector_store.delete_document(user_id=user_id, document_id=document_id)
    except Exception:
        logger.exception("Could not clean up vectors: document_id=%s", document_id)


def _mark_failed(db: Session, document_id: str) -> None:
    document = db.get(Document, document_id)
    if document is not None:
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        document.status = DocumentStatus.FAILED.value
        document.chunk_count = 0
        document.error_message = "Processing failed. Please delete this document and upload it again."
        db.commit()


# ----------------------------- delete -----------------------------


def delete_document(
    db: Session, *, user: User, document_id: str, vector_store: VectorStore
) -> None:
    document = get_owned_document(db, user, document_id)  # ownership check first
    try:
        vector_store.delete_document(user_id=user.id, document_id=document.id)
    except Exception as exc:
        logger.exception("Vector deletion failed: document_id=%s", document.id)
        raise ProcessingFailedError("Could not delete the document right now. Please try again.") from exc
    db.delete(document)  # chunks are removed by ON DELETE CASCADE
    db.commit()
    logger.info("Document deleted: document_id=%s user_id=%s", document_id, user.id)
