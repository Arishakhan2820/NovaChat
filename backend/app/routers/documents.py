"""Document endpoints. Every route requires authentication and checks ownership."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import Principal, enforce_upload_for_principal
from app.ml.embeddings import Embedder, get_embedder
from app.ml.retriever import VectorStore, get_vector_store
from app.models import Document
from app.schemas import DocumentResponse
from app.services import document_service

router = APIRouter(prefix="/documents", tags=["documents"])

DbSession = Annotated[Session, Depends(get_db)]


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_upload_for_principal)],
)
def upload_document(
    principal: Principal,
    db: DbSession,
    embedder: Annotated[Embedder, Depends(get_embedder)],
    vector_store: Annotated[VectorStore, Depends(get_vector_store)],
    file: UploadFile = File(description="A PDF file, max 5 MB"),
) -> Document:
    """Validate, parse, chunk, embed and store a PDF. Runs in a worker thread (sync def),
    so the CPU-heavy embedding step does not block the event loop."""
    return document_service.ingest_pdf(
        db,
        user=principal,
        filename=file.filename,
        content_type=file.content_type,
        stream=file.file,
        embedder=embedder,
        vector_store=vector_store,
    )


@router.get("", response_model=list[DocumentResponse])
def list_my_documents(principal: Principal, db: DbSession) -> list[Document]:
    return document_service.list_documents(db, principal)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_my_document(document_id: str, principal: Principal, db: DbSession) -> Document:
    return document_service.get_owned_document(db, principal, document_id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_document(
    document_id: str,
    principal: Principal,
    db: DbSession,
    vector_store: Annotated[VectorStore, Depends(get_vector_store)],
) -> Response:
    """Deletes the SQLite rows AND the Chroma vectors."""
    document_service.delete_document(
        db, user=principal, document_id=document_id, vector_store=vector_store
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
