import numpy as np
import pytest
from sentence_transformers import SentenceTransformer

from app.ml.embeddings import ChromaONNXEmbedder
from app.ml.retriever import ChunkRecord, VectorStore

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DOCUMENTS = [
    "NovaChat keeps uploaded PDF documents isolated to each guest session.",
    "A guest can ask questions about the pages in an uploaded document.",
    "The application uses SQLite for metadata and Chroma for vector search.",
    "The moon orbits Earth and reflects sunlight at night.",
]
QUERY = "How can a guest search and ask questions about an uploaded PDF?"


def test_onnx_embedder_rejects_unverified_models() -> None:
    with pytest.raises(ValueError, match="supports only"):
        ChromaONNXEmbedder("sentence-transformers/all-mpnet-base-v2", batch_size=32)


@pytest.fixture(scope="module")
def compared_embeddings() -> tuple[np.ndarray, np.ndarray]:
    reference_model = SentenceTransformer(MODEL_NAME, device="cpu")
    onnx_embedder = ChromaONNXEmbedder(MODEL_NAME, batch_size=2)
    texts = [*DOCUMENTS, QUERY]

    reference = reference_model.encode(
        texts,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    onnx = np.asarray(onnx_embedder.embed(texts), dtype=np.float32)
    return reference, onnx


def test_onnx_embeddings_match_sentence_transformers(
    compared_embeddings: tuple[np.ndarray, np.ndarray],
) -> None:
    reference, onnx = compared_embeddings

    assert reference.shape == onnx.shape == (len(DOCUMENTS) + 1, 384)
    np.testing.assert_allclose(np.linalg.norm(onnx, axis=1), 1.0, atol=1e-6)
    cosine_similarity = np.sum(reference * onnx, axis=1)
    assert np.all(cosine_similarity >= 0.9999)


def test_onnx_embeddings_preserve_chroma_retrieval_ranking(
    compared_embeddings: tuple[np.ndarray, np.ndarray],
    tmp_path,
) -> None:
    reference, onnx = compared_embeddings
    reference_store = VectorStore(tmp_path / "reference", "reference")
    onnx_store = VectorStore(tmp_path / "onnx", "onnx")

    for store, embeddings in ((reference_store, reference), (onnx_store, onnx)):
        for index, text in enumerate(DOCUMENTS):
            store.add_chunks(
                user_id="parity-test",
                document_id=f"doc-{index}",
                document_name=f"doc-{index}.pdf",
                chunks=[
                    ChunkRecord(
                        vector_id=f"chunk-{index}",
                        text=text,
                        page_number=1,
                        chunk_index=0,
                    )
                ],
                embeddings=[embeddings[index].tolist()],
            )

    reference_hits = reference_store.search(
        user_id="parity-test",
        query_embedding=reference[-1].tolist(),
        top_k=len(DOCUMENTS),
    )
    onnx_hits = onnx_store.search(
        user_id="parity-test",
        query_embedding=onnx[-1].tolist(),
        top_k=len(DOCUMENTS),
    )

    reference_ranking = [hit.document_id for hit in reference_hits]
    onnx_ranking = [hit.document_id for hit in onnx_hits]
    assert reference_ranking == onnx_ranking
    assert onnx_ranking == ["doc-1", "doc-0", "doc-2", "doc-3"]
