"""Embedding model (sentence-transformers/all-MiniLM-L6-v2).

The model is loaded ONCE per process (lazy, thread-safe) and reused for every request.
Importing sentence-transformers pulls in PyTorch (slow), so the import happens inside
the loader, not at module import time. Tests replace this with a fake via FastAPI
dependency overrides, so no model is downloaded in CI.
"""

import logging
import threading
from functools import lru_cache
from typing import Protocol

from app.config import get_settings

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def warm_up(self) -> None: ...


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str, batch_size: int) -> None:
        self._model_name = model_name
        self._batch_size = batch_size
        self._model = None
        self._lock = threading.Lock()

    def _load(self):  # type: ignore[no-untyped-def]
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    logger.info("Loading embedding model %s (first run downloads ~90 MB)", self._model_name)
                    self._model = SentenceTransformer(self._model_name, device="cpu")
                    logger.info("Embedding model ready")
        return self._model

    def warm_up(self) -> None:
        self._load()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._load().encode(
            texts,
            batch_size=self._batch_size,
            normalize_embeddings=True,  # unit vectors: cosine distance = 1 - dot product
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return vectors.tolist()


@lru_cache
def get_embedder() -> Embedder:
    """Process-wide singleton (also used as a FastAPI dependency)."""
    settings = get_settings()
    return SentenceTransformerEmbedder(settings.embedding_model, settings.embedding_batch_size)
