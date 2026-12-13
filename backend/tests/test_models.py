import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Chat, Document, DocumentChunk, DocumentStatus, Message, User


def _make_user(db: Session, email: str = "a@example.com") -> User:
    user = User(email=email, hashed_password="hashed")
    db.add(user)
    db.commit()
    return user


def test_full_object_graph(db_session: Session) -> None:
    user = _make_user(db_session)
    doc = Document(user_id=user.id, filename="notes.pdf", status=DocumentStatus.READY.value)
    db_session.add(doc)
    db_session.flush()
    db_session.add(
        DocumentChunk(
            document_id=doc.id, user_id=user.id, chunk_index=0,
            page_number=1, content="hello", vector_id="v-1",
        )
    )
    chat = Chat(user_id=user.id, title="First")
    db_session.add(chat)
    db_session.flush()
    db_session.add(Message(chat_id=chat.id, role="user", content="Hi?"))
    db_session.add(
        Message(chat_id=chat.id, role="assistant", content="Hello",
                sources=[{"document": "notes.pdf", "page": 1}])
    )
    db_session.commit()

    loaded = db_session.get(Chat, chat.id)
    assert loaded is not None
    assert [m.role for m in loaded.messages] == ["user", "assistant"]
    assert loaded.messages[1].sources == [{"document": "notes.pdf", "page": 1}]


def test_email_must_be_unique(db_session: Session) -> None:
    _make_user(db_session, "dup@example.com")
    db_session.add(User(email="dup@example.com", hashed_password="x"))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_foreign_keys_are_enforced(db_session: Session) -> None:
    db_session.add(Chat(user_id="does-not-exist", title="orphan"))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_invalid_message_role_rejected(db_session: Session) -> None:
    user = _make_user(db_session)
    chat = Chat(user_id=user.id)
    db_session.add(chat)
    db_session.flush()
    db_session.add(Message(chat_id=chat.id, role="hacker", content="x"))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_chunk_index_unique_per_document(db_session: Session) -> None:
    user = _make_user(db_session)
    doc = Document(user_id=user.id, filename="a.pdf")
    db_session.add(doc)
    db_session.flush()
    for vid in ("v-1", "v-2"):
        db_session.add(
            DocumentChunk(document_id=doc.id, user_id=user.id, chunk_index=0,
                          page_number=1, content="x", vector_id=vid)
        )
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_deleting_user_cascades_everything(db_session: Session) -> None:
    user = _make_user(db_session)
    doc = Document(user_id=user.id, filename="a.pdf")
    chat = Chat(user_id=user.id)
    db_session.add_all([doc, chat])
    db_session.flush()
    db_session.add_all([
        DocumentChunk(document_id=doc.id, user_id=user.id, chunk_index=0,
                      page_number=1, content="x", vector_id="v-1"),
        Message(chat_id=chat.id, role="user", content="q"),
    ])
    db_session.commit()

    db_session.delete(user)
    db_session.commit()

    for model in (Document, DocumentChunk, Chat, Message):
        assert db_session.scalars(select(model)).all() == []
