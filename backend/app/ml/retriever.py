"""Chroma vector store wrapper.

SECURITY: every read and delete is filtered by `user_id`. The filter lives here, in
one place, so no caller can forget it. Callers must pass the *authenticated* user's id,
never a value taken from the request body.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import get_settings

logger = logging.getLogger(__name__)
_ADD_BATCH_SIZE = 500


@dataclass(frozen=True)
class ChunkRecord:
    """A chunk ready to be stored (the embedding is passed separately)."""

    vector_id: str
    text: str
    page_number: int
    chunk_index: int


@dataclass(frozen=True)
class RetrievedChunk:
    vector_id: str
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    text: str
    distance: float  # cosine distance: 0 = identical, 1 = unrelated, 2 = opposite


class VectorStore:
    def __init__(self, persist_dir: Path, collection_name: str) -> None:
        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(persist_dir), settings=ChromaSettings(anonymized_telemetry=False)
        )
        # embedding_function=None: we always supply our own embeddings (MiniLM).
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def add_chunks(
        self,
        *,
        user_id: str,
        document_id: str,
        document_name: str,
        chunks: Sequence[ChunkRecord],
        embeddings: Sequence[Sequence[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have the same length")
        for lo in range(0, len(chunks), _ADD_BATCH_SIZE):
            batch = chunks[lo : lo + _ADD_BATCH_SIZE]
            self._collection.add(
                ids=[c.vector_id for c in batch],
                embeddings=[list(e) for e in embeddings[lo : lo + _ADD_BATCH_SIZE]],
                documents=[c.text for c in batch],
                metadatas=[
                    {
                        "user_id": user_id,
                        "document_id": document_id,
                        "document_name": document_name,
                        "page_number": c.page_number,
                        "chunk_index": c.chunk_index,
                    }
                    for c in batch
                ],
            )

    def delete_document(self, *, user_id: str, document_id: str) -> None:
        """Delete all vectors of one document. Both ids must match, so a user can never
        delete vectors belonging to someone else's document."""
        self._collection.delete(
            where={"$and": [{"document_id": document_id}, {"user_id": user_id}]}
        )

    def count_document_chunks(self, *, user_id: str, document_id: str) -> int:
        found = self._collection.get(
            where={"$and": [{"document_id": document_id}, {"user_id": user_id}]}, include=[]
        )
        return len(found["ids"])

    def search(
        self, *, user_id: str, query_embedding: Sequence[float], top_k: int = 4
    ) -> list[RetrievedChunk]:
        """Nearest chunks among THIS user's documents only, best match first."""
        result = self._collection.query(
            query_embeddings=[list(query_embedding)],
            n_results=top_k,
            where={"user_id": user_id},
            include=["documents", "metadatas", "distances"],
        )
        hits: list[RetrievedChunk] = []
        for vector_id, text, meta, distance in zip(
            result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
        ):
            hits.append(
                RetrievedChunk(
                    vector_id=vector_id,
                    document_id=str(meta["document_id"]),
                    document_name=str(meta["document_name"]),
                    page_number=int(meta["page_number"]),
                    chunk_index=int(meta["chunk_index"]),
                    text=text,
                    distance=float(distance),
                )
            )
        return hits


@lru_cache
def get_vector_store() -> VectorStore:
    """Process-wide singleton (also used as a FastAPI dependency)."""
    try:
        settings = get_settings()
        return VectorStore(settings.chroma_dir, settings.chroma_collection)
    except Exception as exc:
        logger.exception(
            "Vector store initialization failed: "
            "stage=chroma_vector_store_initialization exception_type=%s",
            type(exc).__name__,
        )
        raise
