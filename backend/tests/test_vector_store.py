from app.ml.retriever import ChunkRecord, VectorStore
from tests.conftest import FakeEmbedder


def _add(store: VectorStore, emb: FakeEmbedder, *, user: str, doc: str, texts: list[str], name: str = "d.pdf") -> None:
    records = [ChunkRecord(f"{doc}:{i}", t, page_number=i + 1, chunk_index=i) for i, t in enumerate(texts)]
    store.add_chunks(
        user_id=user, document_id=doc, document_name=name, chunks=records, embeddings=emb.embed(texts)
    )


def test_search_returns_best_match_with_metadata(vector_store: VectorStore, fake_embedder: FakeEmbedder) -> None:
    _add(vector_store, fake_embedder, user="u1", doc="d1",
         texts=["bananas are yellow fruit", "the stock market fell today", "cars have four wheels"],
         name="facts.pdf")
    hits = vector_store.search(user_id="u1", query_embedding=fake_embedder.embed(["yellow bananas"])[0], top_k=3)
    assert hits[0].text == "bananas are yellow fruit"
    assert hits[0].document_name == "facts.pdf"
    assert hits[0].document_id == "d1"
    assert (hits[0].page_number, hits[0].chunk_index) == (1, 0)
    assert hits[0].distance < hits[-1].distance


def test_top_k_limits_results(vector_store: VectorStore, fake_embedder: FakeEmbedder) -> None:
    _add(vector_store, fake_embedder, user="u1", doc="d1", texts=[f"chunk number {i} text" for i in range(10)])
    assert len(vector_store.search(user_id="u1", query_embedding=fake_embedder.embed(["chunk"])[0], top_k=4)) == 4


def test_search_never_returns_another_users_chunks(vector_store: VectorStore, fake_embedder: FakeEmbedder) -> None:
    # B's chunk is a PERFECT match for the query; A must still never see it.
    _add(vector_store, fake_embedder, user="userB", doc="docB", texts=["secret merger plan with Acme"])
    _add(vector_store, fake_embedder, user="userA", doc="docA", texts=["grocery list milk eggs bread"])

    query = fake_embedder.embed(["secret merger plan with Acme"])[0]
    hits_a = vector_store.search(user_id="userA", query_embedding=query, top_k=10)
    assert [h.document_id for h in hits_a] == ["docA"]
    assert all("merger" not in h.text for h in hits_a)

    hits_b = vector_store.search(user_id="userB", query_embedding=query, top_k=10)
    assert [h.document_id for h in hits_b] == ["docB"]


def test_search_with_no_documents_returns_empty(vector_store: VectorStore, fake_embedder: FakeEmbedder) -> None:
    assert vector_store.search(user_id="nobody", query_embedding=fake_embedder.embed(["x"])[0]) == []


def test_delete_document_removes_only_that_document(vector_store: VectorStore, fake_embedder: FakeEmbedder) -> None:
    _add(vector_store, fake_embedder, user="u1", doc="d1", texts=["first doc one", "first doc two"])
    _add(vector_store, fake_embedder, user="u1", doc="d2", texts=["second doc one"])
    vector_store.delete_document(user_id="u1", document_id="d1")
    assert vector_store.count_document_chunks(user_id="u1", document_id="d1") == 0
    assert vector_store.count_document_chunks(user_id="u1", document_id="d2") == 1


def test_delete_requires_matching_owner(vector_store: VectorStore, fake_embedder: FakeEmbedder) -> None:
    _add(vector_store, fake_embedder, user="owner", doc="d1", texts=["private text here"])
    vector_store.delete_document(user_id="attacker", document_id="d1")  # wrong owner: no-op
    assert vector_store.count_document_chunks(user_id="owner", document_id="d1") == 1
