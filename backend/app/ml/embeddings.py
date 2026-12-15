"""CPU ONNX embeddings for sentence-transformers/all-MiniLM-L6-v2.

The model is loaded ONCE per process (lazy, thread-safe) and reused for every request.
Chroma's ONNX implementation preserves the model's 384-dimensional normalized
embeddings without importing PyTorch. Tests replace this with a fake via FastAPI
dependency overrides, except for the explicit embedding parity test.
"""

import logging
import os
import threading
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.config import get_settings

logger = logging.getLogger(__name__)
_SUPPORTED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_VERCEL_ONNX_CACHE_PATH = Path("/tmp/novachat/chroma/onnx_models/all-MiniLM-L6-v2")


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def warm_up(self) -> None: ...


class ChromaONNXEmbedder:
    def __init__(self, model_name: str, batch_size: int) -> None:
        if model_name != _SUPPORTED_MODEL:
            raise ValueError(
                f"Chroma's ONNX embedder supports only {_SUPPORTED_MODEL!r}; "
                f"got {model_name!r}"
            )
        self._model_name = model_name
        self._batch_size = batch_size
        self._model = None
        self._lock = threading.Lock()
        self._ready = False
        self._ready_lock = threading.Lock()

    def _load(self):  # type: ignore[no-untyped-def]
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

                    if os.environ.get("VERCEL") == "1":
                        ONNXMiniLM_L6_V2.DOWNLOAD_PATH = _VERCEL_ONNX_CACHE_PATH

                    logger.info("Loading CPU ONNX embedding model %s", self._model_name)
                    self._model = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
                    logger.info("CPU ONNX embedding model ready")
        return self._model

    def warm_up(self) -> None:
        self.embed(["NovaChat embedding warm-up"])

    def _embed_batches(self, model, texts: list[str]) -> list[list[float]]:  # type: ignore[no-untyped-def]
        vectors = []
        for start in range(0, len(texts), self._batch_size):
            vectors.extend(model(texts[start : start + self._batch_size]))
        return [vector.tolist() for vector in vectors]

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        if self._ready:
            return self._embed_batches(model, texts)
        with self._ready_lock:
            if not self._ready:
                vectors = self._embed_batches(model, texts)
                self._ready = True
                return vectors
        return self._embed_batches(model, texts)


@lru_cache
def get_embedder() -> Embedder:
    """Process-wide singleton (also used as a FastAPI dependency)."""
    settings = get_settings()
    return ChromaONNXEmbedder(settings.embedding_model, settings.embedding_batch_size)
