from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.dependencies import get_chat_embedder, get_chat_vector_store
from app.exceptions import LLMUnavailableError
from app.main import create_app
from app.models import Message
from tests.conftest import FakeEmbedder, FakeLLM, ask, new_chat


@pytest.fixture()
def guest(client: TestClient) -> dict[str, str]:
    response = client.post("/api/auth/guest")
    assert response.status_code == 201
    return {"X-Guest-Session-Id": response.json()["guest_session_id"]}


def test_document_routes_are_not_mounted_when_disabled(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(get_settings(), "documents_enabled", False)

    app = create_app()

    assert not any(path.startswith("/api/documents") for path in app.openapi()["paths"])


def test_general_chat_uses_history_without_embeddings_or_retrieval(
    client: TestClient,
    guest: dict[str, str],
    fake_llm: FakeLLM,
    fake_embedder: FakeEmbedder,
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(get_settings(), "documents_enabled", False)

    def unexpected_call():
        raise AssertionError("document dependency must not be resolved in chatbot mode")

    monkeypatch.setattr("app.dependencies.get_embedder", unexpected_call)
    monkeypatch.setattr("app.dependencies.get_vector_store", unexpected_call)
    monkeypatch.setitem(client.app.dependency_overrides, get_chat_embedder, lambda: None)
    monkeypatch.setitem(client.app.dependency_overrides, get_chat_vector_store, lambda: None)
    chat_id = new_chat(client, guest)

    fake_llm.reply = "Solar panels convert sunlight into electricity."
    first = ask(client, guest, chat_id, "What are solar panels?")
    assert first.status_code == 201
    assert first.json()["found_in_documents"] is False
    assert first.json()["assistant_message"]["sources"] == []

    fake_llm.reply = "They last about 25 years."
    second = ask(client, guest, chat_id, "How long do they last?")
    assert second.status_code == 201
    assert second.json()["assistant_message"]["content"] == fake_llm.reply

    prompt = fake_llm.calls[-1]
    assert [message.role for message in prompt] == ["system", "user", "assistant", "user"]
    assert prompt[1].content == "What are solar panels?"
    assert prompt[2].content == "Solar panels convert sunlight into electricity."
    assert prompt[3].content == "How long do they last?"
    assert fake_embedder.calls == 0


def test_general_chat_failure_does_not_store_a_partial_turn(
    client: TestClient,
    guest: dict[str, str],
    fake_llm: FakeLLM,
    db_session: Session,
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(get_settings(), "documents_enabled", False)
    monkeypatch.setitem(client.app.dependency_overrides, get_chat_embedder, lambda: None)
    monkeypatch.setitem(client.app.dependency_overrides, get_chat_vector_store, lambda: None)
    fake_llm.error = LLMUnavailableError("Cannot reach the configured Groq API.")
    chat_id = new_chat(client, guest)

    response = ask(client, guest, chat_id, "Hello")

    assert response.status_code == 503
    assert response.json()["detail"] == fake_llm.error.detail
    assert db_session.scalars(select(Message).where(Message.chat_id == chat_id)).all() == []


def test_general_chat_requires_a_configured_language_model(
    client: TestClient,
    guest: dict[str, str],
    db_session: Session,
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(get_settings(), "documents_enabled", False)
    monkeypatch.setitem(client.app.dependency_overrides, get_chat_embedder, lambda: None)
    monkeypatch.setitem(client.app.dependency_overrides, get_chat_vector_store, lambda: None)
    from app.ml.llm import get_llm_client

    client.app.dependency_overrides[get_llm_client] = lambda: None
    chat_id = new_chat(client, guest)

    response = ask(client, guest, chat_id, "Hello")

    assert response.status_code == 503
    assert "No language model is configured" in response.json()["detail"]
    assert db_session.scalars(select(Message).where(Message.chat_id == chat_id)).all() == []
