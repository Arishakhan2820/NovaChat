"""Chat endpoints. Every route requires authentication and checks ownership
(another user's chat id returns the same 404 as a chat that does not exist)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    Principal,
    enforce_chat_for_principal,
    get_chat_embedder,
    get_chat_vector_store,
)
from app.ml.embeddings import Embedder
from app.ml.llm import LLMClient, get_llm_client
from app.ml.retriever import VectorStore
from app.models import Chat
from app.schemas import (
    AskRequest,
    AskResponse,
    ChatCreateRequest,
    ChatDetailResponse,
    ChatListResponse,
    ChatRenameRequest,
    ChatResponse,
    ChatSummary,
    MessageResponse,
)
from app.services import chat_service

router = APIRouter(prefix="/chats", tags=["chats"])

DbSession = Annotated[Session, Depends(get_db)]


@router.post("", response_model=ChatResponse, status_code=status.HTTP_201_CREATED)
def create_chat(
    principal: Principal, db: DbSession, payload: ChatCreateRequest | None = None
) -> Chat:
    return chat_service.create_chat(db, principal, payload.title if payload else None)


@router.get("", response_model=ChatListResponse)
def list_my_chats(
    principal: Principal,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ChatListResponse:
    """Your chats, most recent activity first."""
    items, total = chat_service.list_chats(db, principal, limit=limit, offset=offset)
    return ChatListResponse(
        items=[ChatSummary.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{chat_id}", response_model=ChatDetailResponse)
def get_my_chat(
    chat_id: str,
    principal: Principal,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ChatDetailResponse:
    """Chat history, oldest message first. For the latest page use offset = message_count - limit."""
    chat, messages, total = chat_service.get_chat_with_messages(
        db, principal, chat_id, limit=limit, offset=offset
    )
    return ChatDetailResponse(
        id=chat.id,
        title=chat.title,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
        message_count=total,
        limit=limit,
        offset=offset,
        messages=[MessageResponse.model_validate(m) for m in messages],
    )


@router.patch("/{chat_id}", response_model=ChatResponse)
def rename_my_chat(
    chat_id: str, payload: ChatRenameRequest, principal: Principal, db: DbSession
) -> Chat:
    return chat_service.rename_chat(db, principal, chat_id, payload.title)


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_chat(chat_id: str, principal: Principal, db: DbSession) -> Response:
    """Deletes the chat and its messages. Your documents are not affected."""
    chat_service.delete_chat(db, principal, chat_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{chat_id}/messages",
    response_model=AskResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_chat_for_principal)],
)
def ask_question(
    chat_id: str,
    payload: AskRequest,
    principal: Principal,
    db: DbSession,
    embedder: Annotated[Embedder | None, Depends(get_chat_embedder)],
    vector_store: Annotated[VectorStore | None, Depends(get_chat_vector_store)],
    llm: Annotated[LLMClient | None, Depends(get_llm_client)],
) -> AskResponse:
    """Ask a question about YOUR uploaded documents (earlier turns of this chat help with follow-ups).

    Runs in a worker thread (sync def), so a slow local LLM does not block other requests."""
    chat, user_message, assistant_message, found = chat_service.ask_in_chat(
        db,
        user=principal,
        chat_id=chat_id,
        question=payload.content,
        embedder=embedder,
        vector_store=vector_store,
        llm=llm,
    )
    return AskResponse(
        chat_id=chat.id,
        chat_title=chat.title,
        found_in_documents=found,
        user_message=MessageResponse.model_validate(user_message),
        assistant_message=MessageResponse.model_validate(assistant_message),
    )
