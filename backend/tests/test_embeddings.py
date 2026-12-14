from pathlib import Path

import chromadb.utils.embedding_functions as chroma_embedding_functions

from app.ml.embeddings import ChromaONNXEmbedder


def test_vercel_onnx_cache_is_set_before_initialization(monkeypatch) -> None:
    expected_path = Path("/tmp/novachat/chroma/onnx_models/all-MiniLM-L6-v2")
    monkeypatch.setenv("VERCEL", "1")

    class FakeONNXMiniLM:
        DOWNLOAD_PATH = Path("/home/read-only-cache")

        def __init__(self, *, preferred_providers: list[str]) -> None:
            self.initialized_cache_path = self.DOWNLOAD_PATH

    monkeypatch.setattr(
        chroma_embedding_functions, "ONNXMiniLM_L6_V2", FakeONNXMiniLM
    )

    embedder = ChromaONNXEmbedder(
        "sentence-transformers/all-MiniLM-L6-v2", batch_size=32
    )
    model = embedder._load()

    assert FakeONNXMiniLM.DOWNLOAD_PATH.as_posix() == expected_path.as_posix()
    assert model.initialized_cache_path.as_posix() == expected_path.as_posix()
