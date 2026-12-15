"""Chats: create, list, read, rename, delete, and answer questions inside a chat."""

import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.exceptions import (
    ChatFullError,
    ChatNotFoundError,
    ChatQuotaExceededError,
    LLMResponseError,
    LLMUnavailableError,
)
from app.ml.embeddings import Embedder
from app.ml.llm import LLMClient
from app.ml.prompt import HistoryTurn, build_conversation_messages
from app.ml.retriever import VectorStore
from app.models import Chat, Message, MessageRole, User
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

DEFAULT_CHAT_TITLE = "New chat"
TITLE_MAX_CHARS = 60
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class ChatSummaryData:
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int
    last_message_at: datetime | None


def make_chat_title(question: str, max_chars: int = TITLE_MAX_CHARS) -> str:
    """A short, safe title from the first question (plain text; the UI must escape it anyway)."""
    text = " ".join(_CONTROL_CHARS.sub("", question).split())
    if len(text) <= max_chars:
        return text or DEFAULT_CHAT_TITLE
    cut = text[: max_chars - 1]
    space = cut.rfind(" ")
    if space >= max_chars // 2:  # prefer cutting at a word boundary
        cut = cut[:space]
    return cut.rstrip(" ,.;:-") + "…"


# ----------------------------- create / read -----------------------------


def create_chat(db: Session, user: User, title: str | None) -> Chat:
    settings = get_settings()
    count = db.scalar(select(func.count()).select_from(Chat).where(Chat.user_id == user.id)) or 0
    if count >= settings.max_chats_per_user:
        raise ChatQuotaExceededError(
            f"Chat limit reached ({settings.max_chats_per_user}). Delete a chat before creating another."
        )
    chat = Chat(user_id=user.id, title=title or DEFAULT_CHAT_TITLE)
    db.add(chat)
    db.commit()
    logger.info("Chat created: chat_id=%s user_id=%s", chat.id, user.id)
    return chat


def get_owned_chat(db: Session, user: User, chat_id: str) -> Chat:
    """404 for both 'does not exist' and 'belongs to someone else'."""
    chat = db.scalar(select(Chat).where(Chat.id == chat_id, Chat.user_id == user.id))
    if chat is None:
        raise ChatNotFoundError()
    return chat


def list_chats(
    db: Session, user: User, *, limit: int, offset: int
) -> tuple[list[ChatSummaryData], int]:
    """The user's chats, most recent activity first, with message counts."""
    total = db.scalar(select(func.count()).select_from(Chat).where(Chat.user_id == user.id)) or 0
    rows = db.execute(
        select(Chat, func.count(Message.id), func.max(Message.created_at))
        .outerjoin(Message, Message.chat_id == Chat.id)
        .where(Chat.user_id == user.id)
        .group_by(Chat.id)
        .order_by(Chat.updated_at.desc(), Chat.id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        ChatSummaryData(
            id=chat.id,
            title=chat.title,
            created_at=chat.created_at,
            updated_at=chat.updated_at,
            message_count=count,
            last_message_at=last,
        )
        for chat, count, last in rows
    ]
    return items, total


def _count_messages(db: Session, chat_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Message).where(Message.chat_id == chat_id)) or 0


def get_chat_with_messages(
    db: Session, user: User, chat_id: str, *, limit: int, offset: int
) -> tuple[Chat, list[Message], int]:
    """Messages oldest-first. To show the latest page, ask with offset = max(0, total - limit)."""
    chat = get_owned_chat(db, user, chat_id)
    total = _count_messages(db, chat.id)
    messages = list(
        db.scalars(
            select(Message)
            .where(Message.chat_id == chat.id)
            .order_by(Message.created_at, Message.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return chat, messages, total


# ----------------------------- rename / delete -----------------------------


def rename_chat(db: Session, user: User, chat_id: str, title: str) -> Chat:
    chat = get_owned_chat(db, user, chat_id)
    # Renaming is not "activity": keep updated_at so the sidebar order does not jump.
    db.execute(update(Chat).where(Chat.id == chat.id).values(title=title, updated_at=Chat.updated_at))
    db.commit()
    db.refresh(chat)
    return chat


def delete_chat(db: Session, user: User, chat_id: str) -> None:
    """Deletes the chat and its messages (ON DELETE CASCADE). Documents are NOT touched."""
    chat = get_owned_chat(db, user, chat_id)
    db.delete(chat)
    db.commit()
    logger.info("Chat deleted: chat_id=%s user_id=%s", chat_id, user.id)


# ----------------------------- ask -----------------------------


def _recent_history(db: Session, chat_id: str, turns: int) -> list[HistoryTurn]:
    if turns <= 0:
        return []
    rows = db.scalars(
        select(Message)
        .where(Message.chat_id == chat_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(turns * 2)
    ).all()
    return [HistoryTurn(role=m.role, content=m.content) for m in reversed(rows)]  # type: ignore[arg-type]


def ask_in_chat(
    db: Session,
    *,
    user: User,
    chat_id: str,
    question: str,
    embedder: Embedder | None,
    vector_store: VectorStore | None,
    llm: LLMClient | None,
) -> tuple[Chat, Message, Message, bool]:
    """Answer a question and store both messages.

    Nothing is stored if answering fails (LLM down, timeout...), so the history never
    contains a question without an answer. The user's turn is stamped when it arrived."""
    settings = get_settings()
    chat = get_owned_chat(db, user, chat_id)

    message_count = _count_messages(db, chat.id)
    if message_count + 2 > settings.max_messages_per_chat:  # checked BEFORE any slow work
        raise ChatFullError()

    history = _recent_history(db, chat.id, settings.rag_history_turns)
    asked_at = utcnow()

    if settings.documents_enabled:
        if embedder is None or vector_store is None:
            raise RuntimeError("Document features are enabled but retrieval dependencies are unavailable")
        from app.services import rag_service

        result = rag_service.answer_question(
            db,
            user=user,
            question=question,
            embedder=embedder,
            vector_store=vector_store,
            llm=llm,
            history=history,
        )
        answer = result.answer
        sources = [asdict(source) for source in result.sources]
        found_in_documents = result.found
    else:
        if llm is None:
            raise LLMUnavailableError("No language model is configured. Configure an LLM provider and try again.")
        answer = llm.chat(build_conversation_messages(question, history=history)).strip()
        if not answer:
            raise LLMResponseError("The language model returned an empty answer")
        sources = []
        found_in_documents = False

    answered_at = max(utcnow(), asked_at + timedelta(microseconds=1))  # keeps ordering strict
    user_message = Message(
        chat_id=chat.id, role=MessageRole.USER.value, content=question, created_at=asked_at
    )
    assistant_message = Message(
        chat_id=chat.id,
        role=MessageRole.ASSISTANT.value,
        content=answer,
        sources=sources,
        created_at=answered_at,
    )
    db.add_all([user_message, assistant_message])
    if message_count == 0 and chat.title == DEFAULT_CHAT_TITLE:
        chat.title = make_chat_title(question)
    chat.updated_at = answered_at
    db.commit()
    return chat, user_message, assistant_message, found_in_documents
