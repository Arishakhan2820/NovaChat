"""Shared fixtures. Env vars are set BEFORE importing the app so tests never
touch the real database or use production-strength (slow) hashing."""

import os
import tempfile
from collections.abc import Generator
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="novachat-tests-"))

# ISOLATION: tests must never depend on the developer's machine. Ignore backend/.env and drop any
# setting that is lying around in the shell (e.g. a leftover `$env:LLM_PROVIDER = "none"`).
os.environ["NOVACHAT_ENV_FILE"] = str(_TMP_DIR / "no-such.env")  # a file that does not exist
from app.config import Settings  # noqa: E402  (only defines the class; reads no settings yet)

for _name in Settings.model_fields:
    os.environ.pop(_name.upper(), None)

os.environ["ENVIRONMENT"] = "testing"
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DIR / 'test.db'}"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-that-is-at-least-32-characters-long"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing in tests only
os.environ["UPLOAD_DIR"] = str(_TMP_DIR / "uploads")
os.environ["CHROMA_DIR"] = str(_TMP_DIR / "chroma-default")
os.environ["DOCUMENTS_ENABLED"] = "true"
os.environ["EMBEDDING_PRELOAD"] = "false"  # never load the real model in tests
os.environ["RAG_MAX_DISTANCE"] = "0.8"  # the fake bag-of-words embedder scores lower than MiniLM

import hashlib  # noqa: E402
import re  # noqa: E402
import math  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import models  # noqa: E402,F401
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.dependencies import get_chat_embedder, get_chat_vector_store  # noqa: E402
from app.main import app  # noqa: E402
from app.ml.embeddings import get_embedder  # noqa: E402
from app.ml.llm import ChatMessage, get_llm_client  # noqa: E402
from app.ml.retriever import VectorStore, get_vector_store  # noqa: E402
from app.utils.rate_limit import reset_all_rate_limiters  # noqa: E402

USER_EMAIL = "alice@example.com"
USER_PASSWORD = "Str0ngPassw0rd"
REFRESH_COOKIE = "novachat_refresh"


@pytest.fixture(autouse=True)
def clean_state() -> Generator[None, None, None]:
    """Fresh empty schema and fresh rate-limit counters for every test."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    reset_all_rate_limiters()
    yield


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


class FakeEmbedder:
    """Deterministic bag-of-words embedder (384 dims, unit length).

    Texts that share words get similar vectors, which is enough to test retrieval and
    isolation logic without downloading the real model."""

    DIM = 384

    def __init__(self) -> None:
        self.calls = 0

    def warm_up(self) -> None:
        return None

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.DIM
        for token in re.findall(r"\w+", text.lower()):
            vec[int(hashlib.md5(token.encode()).hexdigest(), 16) % self.DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0:
            vec[0], norm = 1.0, 1.0
        return [v / norm for v in vec]


class FakeLLM:
    """Records every prompt it receives; returns a canned answer or raises a canned error."""

    def __init__(self) -> None:
        self.reply = "I can help with that."
        self.error: Exception | None = None
        self.calls: list[list[ChatMessage]] = []

    def chat(self, messages) -> str:  # type: ignore[no-untyped-def]
        self.calls.append(list(messages))
        if self.error is not None:
            raise self.error
        return self.reply


@pytest.fixture()
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture()
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture()
def vector_store(tmp_path) -> VectorStore:  # type: ignore[no-untyped-def]
    """A real Chroma store in a throw-away folder, fresh for every test."""
    return VectorStore(tmp_path / "chroma", "test_chunks")


@pytest.fixture()
def client(
    fake_embedder: FakeEmbedder, vector_store: VectorStore, fake_llm: FakeLLM
) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_embedder] = lambda: fake_embedder
    app.dependency_overrides[get_vector_store] = lambda: vector_store
    app.dependency_overrides[get_chat_embedder] = lambda: fake_embedder
    app.dependency_overrides[get_chat_vector_store] = lambda: vector_store
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def register(client: TestClient, email: str = USER_EMAIL, password: str = USER_PASSWORD):
    return client.post("/api/auth/register", json={"email": email, "password": password})


def login(client: TestClient, email: str = USER_EMAIL, password: str = USER_PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


@pytest.fixture()
def registered_user(client: TestClient) -> dict:
    response = register(client)
    assert response.status_code == 201
    return response.json()


@pytest.fixture()
def access_token(client: TestClient, registered_user: dict) -> str:
    response = login(client)
    assert response.status_code == 200
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def auth_headers_for(client: TestClient, email: str, password: str = USER_PASSWORD) -> dict[str, str]:
    """Register + log in a user and return ready-to-use Authorization headers."""
    assert register(client, email, password).status_code == 201
    response = login(client, email, password)
    assert response.status_code == 200
    return bearer(response.json()["access_token"])


def set_refresh_cookie(client: TestClient, value: str) -> None:
    """Replace the refresh cookie. Clears first: newer HTTP clients would otherwise send
    BOTH the old and the new cookie when the same name is set twice."""
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE, value, path="/api/auth")


def upload_pdf(client: TestClient, headers: dict[str, str], data: bytes, filename: str = "doc.pdf"):
    return client.post(
        "/api/documents/upload", headers=headers, files={"file": (filename, data, "application/pdf")}
    )


def new_chat(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post("/api/chats", headers=headers, json={})
    assert response.status_code == 201
    return response.json()["id"]


def ask(client: TestClient, headers: dict[str, str], chat_id: str, question: str):
    return client.post(f"/api/chats/{chat_id}/messages", headers=headers, json={"content": question})
