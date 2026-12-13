import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.main import app
from app.ml.embeddings import get_embedder
from app.ml.retriever import VectorStore, get_vector_store
from app.models import Document, DocumentChunk
from tests.conftest import FakeEmbedder, auth_headers_for
from tests.pdf_factory import make_blank_pdf, make_encrypted_pdf, make_pdf

UPLOAD = "/api/documents/upload"
PAGE_1 = "Bananas are yellow fruit grown in tropical countries around the world."
PAGE_2 = "The stock market fell sharply today after the central bank announcement."
GOOD_PDF = make_pdf([PAGE_1, PAGE_2])


def upload(client: TestClient, headers: dict, data: bytes = GOOD_PDF, filename: str = "facts.pdf",
           content_type: str = "application/pdf"):
    return client.post(UPLOAD, headers=headers, files={"file": (filename, data, content_type)})


def temp_files() -> list:
    temp_dir = get_settings().temp_upload_dir
    return list(temp_dir.glob("*")) if temp_dir.exists() else []


def user_id_of(client: TestClient, headers: dict) -> str:
    return client.get("/api/auth/me", headers=headers).json()["id"]


@pytest.fixture()
def alice(client: TestClient) -> dict:
    return auth_headers_for(client, "alice@example.com")


@pytest.fixture()
def bob(client: TestClient) -> dict:
    return auth_headers_for(client, "bob@example.com")


# ----------------------------- upload: success -----------------------------


def test_upload_success_stores_everything(
    client: TestClient, alice: dict, db_session: Session, vector_store: VectorStore, fake_embedder: FakeEmbedder
) -> None:
    response = upload(client, alice)
    assert response.status_code == 201
    body = response.json()
    assert body["filename"] == "facts.pdf"
    assert body["status"] == "ready"
    assert body["page_count"] == 2
    assert body["chunk_count"] >= 2
    assert body["file_size_bytes"] == len(GOOD_PDF)
    assert set(body) == {"id", "filename", "file_size_bytes", "page_count", "chunk_count",
                         "status", "error_message", "created_at"}

    chunks = db_session.scalars(select(DocumentChunk).where(DocumentChunk.document_id == body["id"])).all()
    assert len(chunks) == body["chunk_count"]
    assert {c.page_number for c in chunks} == {1, 2}
    assert all(c.vector_id == f"{body['id']}:{c.chunk_index}" for c in chunks)

    uid = user_id_of(client, alice)
    assert vector_store.count_document_chunks(user_id=uid, document_id=body["id"]) == body["chunk_count"]
    hits = vector_store.search(user_id=uid, query_embedding=fake_embedder.embed(["yellow bananas"])[0], top_k=4)
    assert hits[0].document_name == "facts.pdf" and hits[0].page_number == 1
    assert temp_files() == []  # temp file deleted after processing


def test_client_filename_never_reaches_the_filesystem(client: TestClient, alice: dict) -> None:
    response = upload(client, alice, filename="../../evil.pdf")
    assert response.status_code == 201
    assert response.json()["filename"] == "evil.pdf"
    upload_dir = get_settings().upload_dir
    assert not [p for p in upload_dir.rglob("*") if "evil" in p.name]
    assert temp_files() == []


# ----------------------------- upload: rejections -----------------------------


@pytest.mark.parametrize(
    ("filename", "data", "content_type", "expected_status"),
    [
        ("notes.txt", GOOD_PDF, "application/pdf", 415),
        ("notes.pdf", GOOD_PDF, "text/plain", 415),
        ("notes.pdf", b"MZ\x90\x00" + b"\x00" * 200, "application/pdf", 415),
        ("notes.pdf", b"<html><script>alert(1)</script></html>", "application/pdf", 415),
        ("notes.pdf", b"", "application/pdf", 422),
        ("notes.pdf", b"%PDF-1.4\nnot really a pdf at all", "application/pdf", 422),
        ("notes.pdf", make_pdf([PAGE_1])[:100], "application/pdf", 422),
        ("notes.pdf", make_blank_pdf(2), "application/pdf", 422),
        ("notes.pdf", make_encrypted_pdf("s3cret"), "application/pdf", 422),
    ],
    ids=["bad-extension", "bad-mime", "exe-as-pdf", "html-as-pdf", "empty", "corrupt",
         "truncated", "scanned", "encrypted"],
)
def test_bad_uploads_are_rejected_and_leave_nothing_behind(
    client: TestClient, alice: dict, filename: str, data: bytes, content_type: str, expected_status: int
) -> None:
    response = upload(client, alice, data, filename, content_type)
    assert response.status_code == expected_status
    assert "detail" in response.json()
    assert client.get("/api/documents", headers=alice).json() == []
    assert temp_files() == []


def test_scanned_pdf_error_is_explained(client: TestClient, alice: dict) -> None:
    detail = upload(client, alice, make_blank_pdf()).json()["detail"]
    assert "scanned" in detail and "OCR" in detail


def test_file_just_over_the_limit_is_rejected_by_the_endpoint(client: TestClient, alice: dict) -> None:
    limit = get_settings().max_upload_bytes
    data = b"%PDF-" + b"0" * (limit - 4)  # exactly limit + 1 bytes
    response = upload(client, alice, data)
    assert response.status_code == 413
    assert client.get("/api/documents", headers=alice).json() == []
    assert temp_files() == []


def test_huge_upload_is_rejected_before_the_body_is_read(client: TestClient, alice: dict) -> None:
    data = b"%PDF-" + b"0" * (6 * 1024 * 1024)
    assert upload(client, alice, data).status_code == 413  # stopped by middleware (Content-Length)
    assert temp_files() == []


def test_upload_without_content_length_is_rejected(client: TestClient, alice: dict) -> None:
    response = client.post(UPLOAD, headers=alice, content=(chunk for chunk in [b"x", b"y"]))
    assert response.status_code == 411


def test_too_many_pages_rejected(client: TestClient, alice: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_pdf_pages", 1)
    assert upload(client, alice).status_code == 422  # GOOD_PDF has 2 pages


def test_document_quota(client: TestClient, alice: dict, bob: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_documents_per_user", 1)
    assert upload(client, alice).status_code == 201
    assert upload(client, alice).status_code == 403
    assert upload(client, bob).status_code == 201  # quota is per user


def test_upload_rate_limit(client: TestClient, alice: dict) -> None:
    for _ in range(10):
        assert upload(client, alice).status_code == 201
    blocked = upload(client, alice)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


# ----------------------------- authentication -----------------------------


def test_every_document_route_requires_login(client: TestClient) -> None:
    assert client.post(UPLOAD, files={"file": ("a.pdf", GOOD_PDF, "application/pdf")}).status_code == 401
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents/some-id").status_code == 401
    assert client.delete("/api/documents/some-id").status_code == 401


# ----------------------------- cross-user isolation -----------------------------


def test_users_only_see_their_own_documents(client: TestClient, alice: dict, bob: dict) -> None:
    doc_a = upload(client, alice, filename="alice.pdf").json()
    doc_b = upload(client, bob, filename="bob.pdf").json()

    assert [d["id"] for d in client.get("/api/documents", headers=alice).json()] == [doc_a["id"]]
    assert [d["id"] for d in client.get("/api/documents", headers=bob).json()] == [doc_b["id"]]
    assert client.get(f"/api/documents/{doc_a['id']}", headers=alice).status_code == 200


def test_user_cannot_read_or_delete_another_users_document(
    client: TestClient, alice: dict, bob: dict, vector_store: VectorStore
) -> None:
    doc = upload(client, alice).json()

    assert client.get(f"/api/documents/{doc['id']}", headers=bob).status_code == 404
    assert client.delete(f"/api/documents/{doc['id']}", headers=bob).status_code == 404
    # same answer as for an id that never existed: no way to probe which ids exist
    assert client.get("/api/documents/does-not-exist", headers=bob).json() == \
        client.get(f"/api/documents/{doc['id']}", headers=bob).json()

    # Alice's document and vectors are untouched
    assert client.get(f"/api/documents/{doc['id']}", headers=alice).status_code == 200
    uid_a = user_id_of(client, alice)
    assert vector_store.count_document_chunks(user_id=uid_a, document_id=doc["id"]) == doc["chunk_count"]


def test_vectors_are_tagged_with_the_authenticated_user_and_isolated(
    client: TestClient, alice: dict, bob: dict, vector_store: VectorStore, fake_embedder: FakeEmbedder
) -> None:
    doc_a = upload(client, alice, make_pdf(["Alice private banana smoothie recipe notes."])).json()
    doc_b = upload(client, bob, make_pdf(["Bob quarterly budget spreadsheet summary."])).json()
    query = fake_embedder.embed(["Alice private banana smoothie recipe notes."])[0]

    bob_hits = vector_store.search(user_id=user_id_of(client, bob), query_embedding=query, top_k=10)
    assert {h.document_id for h in bob_hits} == {doc_b["id"]}
    alice_hits = vector_store.search(user_id=user_id_of(client, alice), query_embedding=query, top_k=10)
    assert {h.document_id for h in alice_hits} == {doc_a["id"]}


# ----------------------------- delete -----------------------------


def test_delete_removes_rows_and_vectors(
    client: TestClient, alice: dict, db_session: Session, vector_store: VectorStore
) -> None:
    doc = upload(client, alice).json()
    uid = user_id_of(client, alice)
    assert vector_store.count_document_chunks(user_id=uid, document_id=doc["id"]) > 0

    assert client.delete(f"/api/documents/{doc['id']}", headers=alice).status_code == 204

    assert vector_store.count_document_chunks(user_id=uid, document_id=doc["id"]) == 0
    db_session.expire_all()
    assert db_session.get(Document, doc["id"]) is None
    assert db_session.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc["id"])).all() == []
    assert client.get("/api/documents", headers=alice).json() == []
    assert client.delete(f"/api/documents/{doc['id']}", headers=alice).status_code == 404


def test_deleting_one_document_keeps_the_other(client: TestClient, alice: dict, vector_store: VectorStore) -> None:
    first = upload(client, alice, filename="one.pdf").json()
    second = upload(client, alice, filename="two.pdf").json()
    client.delete(f"/api/documents/{first['id']}", headers=alice)
    uid = user_id_of(client, alice)
    assert vector_store.count_document_chunks(user_id=uid, document_id=second["id"]) == second["chunk_count"]


# ----------------------------- failure handling -----------------------------


class ExplodingEmbedder:
    def warm_up(self) -> None: ...

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("model crashed")


class FlakyStore:
    """Wraps the real store and fails selected operations."""

    def __init__(self, real: VectorStore, fail_add: bool = False, fail_delete: bool = False) -> None:
        self._real, self._fail_add, self._fail_delete = real, fail_add, fail_delete

    def add_chunks(self, **kwargs):  # type: ignore[no-untyped-def]
        if self._fail_add:
            self._real.add_chunks(**{**kwargs, "chunks": kwargs["chunks"][:1], "embeddings": kwargs["embeddings"][:1]})
            raise RuntimeError("chroma crashed half-way")
        return self._real.add_chunks(**kwargs)

    def delete_document(self, **kwargs):  # type: ignore[no-untyped-def]
        if self._fail_delete:
            raise RuntimeError("chroma unavailable")
        return self._real.delete_document(**kwargs)

    def count_document_chunks(self, **kwargs):  # type: ignore[no-untyped-def]
        return self._real.count_document_chunks(**kwargs)


def test_embedding_failure_marks_document_failed_and_cleans_up(
    client: TestClient, alice: dict, db_session: Session
) -> None:
    app.dependency_overrides[get_embedder] = lambda: ExplodingEmbedder()
    response = upload(client, alice)
    assert response.status_code == 503

    documents = client.get("/api/documents", headers=alice).json()
    assert len(documents) == 1
    assert documents[0]["status"] == "failed"
    assert documents[0]["chunk_count"] == 0
    assert "model crashed" not in str(documents[0])  # internal error text is never exposed
    assert db_session.scalars(select(DocumentChunk)).all() == []
    assert temp_files() == []
    # a failed document can be deleted normally
    assert client.delete(f"/api/documents/{documents[0]['id']}", headers=alice).status_code == 204


def test_partial_vector_write_is_rolled_back(
    client: TestClient, alice: dict, vector_store: VectorStore, db_session: Session
) -> None:
    app.dependency_overrides[get_vector_store] = lambda: FlakyStore(vector_store, fail_add=True)
    assert upload(client, alice).status_code == 503

    doc = client.get("/api/documents", headers=alice).json()[0]
    assert doc["status"] == "failed"
    uid = user_id_of(client, alice)
    assert vector_store.count_document_chunks(user_id=uid, document_id=doc["id"]) == 0  # no orphan vectors
    assert db_session.scalars(select(DocumentChunk)).all() == []


def test_failed_vector_delete_keeps_the_document_so_it_can_be_retried(
    client: TestClient, alice: dict, vector_store: VectorStore, db_session: Session
) -> None:
    doc = upload(client, alice).json()
    app.dependency_overrides[get_vector_store] = lambda: FlakyStore(vector_store, fail_delete=True)

    assert client.delete(f"/api/documents/{doc['id']}", headers=alice).status_code == 503
    assert client.get(f"/api/documents/{doc['id']}", headers=alice).json()["status"] == "ready"

    app.dependency_overrides[get_vector_store] = lambda: vector_store  # store recovers
    assert client.delete(f"/api/documents/{doc['id']}", headers=alice).status_code == 204
