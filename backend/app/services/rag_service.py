"""Retrieval-augmented answering.

Flow: embed question -> user-scoped vector search (over-fetch) -> drop weak matches
-> drop vectors whose document no longer exists -> if nothing is left, answer with a fixed
"not found" message WITHOUT calling the LLM -> otherwise build a delimited prompt within the
token/context budget -> call the LLM -> return answer + the exact sources that were sent.
"""

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.exceptions import LLMResponseError, ProcessingFailedError
from app.ml.embeddings import Embedder
from app.ml.llm import LLMClient
from app.ml.prompt import (
    REFUSAL_SENTENCE,
    ContextChunk,
    HistoryTurn,
    build_messages,
    fit_to_budget,
    looks_like_injection,
    prompt_overhead_tokens,
    trim_history,
)
from app.ml.query import build_retrieval_query, looks_like_followup
from app.ml.retriever import RetrievedChunk, VectorStore
from app.models import Document, DocumentStatus, User

# Logging policy: ids, counts and timings only. Never questions, answers or document text.
logger = logging.getLogger(__name__)

NOT_FOUND_MESSAGE = f"{REFUSAL_SENTENCE} I could not find relevant information in them."
_SNIPPET_CHARS = 300


@dataclass(frozen=True)
class Source:
    ref: int
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    snippet: str
    relevance: float  # cosine similarity (1 - distance); useful for tuning RAG_MAX_DISTANCE


@dataclass(frozen=True)
class RagAnswer:
    answer: str
    sources: list[Source]
    found: bool  # False = answered with the "not found in documents" message


def _search_user_documents(
    db: Session, *, user: User, text: str, embedder: Embedder, vector_store: VectorStore
) -> list[RetrievedChunk]:
    """One user-scoped search: relevant enough, and the document still exists and is theirs."""
    settings = get_settings()
    try:
        query_embedding = embedder.embed([text])[0]
        # Over-fetch: some hits may be filtered out below (weak matches, stale vectors).
        hits = vector_store.search(
            user_id=user.id, query_embedding=query_embedding, top_k=settings.rag_top_k * 2
        )
    except Exception as exc:
        logger.exception("Retrieval failed (%s)", type(exc).__name__)
        raise ProcessingFailedError("Could not search your documents right now. Please try again.") from exc

    relevant = [h for h in hits if h.distance <= settings.rag_max_distance]
    if not relevant:
        return []

    # Second isolation layer + stale-vector guard: the document must exist, be ready,
    # and belong to this user according to SQLite (the source of truth).
    live_ids = set(
        db.scalars(
            select(Document.id).where(
                Document.id.in_({h.document_id for h in relevant}),
                Document.user_id == user.id,
                Document.status == DocumentStatus.READY.value,
            )
        )
    )
    return [h for h in relevant if h.document_id in live_ids][: settings.rag_top_k]


def retrieve_relevant_chunks(
    db: Session,
    *,
    user: User,
    question: str,
    embedder: Embedder,
    vector_store: VectorStore,
    history_questions: Sequence[str] = (),
) -> list[RetrievedChunk]:
    """Top chunks from THIS user's documents. The question is searched on its own first;
    only if that finds nothing and it looks like a follow-up ("how long do they last?") is the
    search repeated with the chat's previous questions added."""
    settings = get_settings()
    chunks = _search_user_documents(db, user=user, text=question, embedder=embedder, vector_store=vector_store)
    if chunks or not history_questions or not looks_like_followup(question):
        return chunks

    combined = build_retrieval_query(question, history_questions, max_previous=settings.rag_history_turns)
    logger.info("RAG: follow-up search with chat context (user_id=%s)", user.id)
    return _search_user_documents(db, user=user, text=combined, embedder=embedder, vector_store=vector_store)


def _snippet(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= _SNIPPET_CHARS else flat[: _SNIPPET_CHARS - 1].rstrip() + "…"


def _extractive_answer(sources: list[Source]) -> str:
    """LLM_PROVIDER=none: no model, just show the best matching passages."""
    lines = ["No language model is configured (LLM_PROVIDER=none). Most relevant passages:"]
    lines += [f"[{s.ref}] (page {s.page_number}) {s.snippet}" for s in sources]
    return "\n\n".join(lines)


def _is_refusal(answer: str) -> bool:
    return answer.lstrip(" \t\r\n\"'“”").lower().startswith(REFUSAL_SENTENCE.lower().rstrip("."))


def answer_question(
    db: Session,
    *,
    user: User,
    question: str,
    embedder: Embedder,
    vector_store: VectorStore,
    llm: LLMClient | None,
    history: Sequence[HistoryTurn] = (),
) -> RagAnswer:
    settings = get_settings()
    started = time.monotonic()
    history = trim_history(history)

    retrieved = retrieve_relevant_chunks(
        db,
        user=user,
        question=question,
        embedder=embedder,
        vector_store=vector_store,
        history_questions=[t.content for t in history if t.role == "user"],
    )
    if not retrieved:
        logger.info("RAG: nothing relevant (user_id=%s)", user.id)
        return RagAnswer(NOT_FOUND_MESSAGE, [], found=False)

    # Release the DB connection/transaction BEFORE the slow LLM call (can take minutes on CPU).
    db.commit()

    candidates = [ContextChunk(ref=i, page_number=c.page_number, text=c.text) for i, c in enumerate(retrieved, 1)]
    for chunk, meta in zip(candidates, retrieved):
        if looks_like_injection(chunk.text):
            logger.warning("Possible prompt injection in retrieved text: document_id=%s", meta.document_id)

    token_budget = settings.llm_num_ctx - settings.llm_max_tokens - prompt_overhead_tokens(question, history)
    context = fit_to_budget(
        candidates, max_chars=settings.rag_max_context_chars, max_tokens=max(token_budget, 0)
    )
    if not context:  # only possible with absurd settings; fail safe rather than call the LLM blind
        return RagAnswer(NOT_FOUND_MESSAGE, [], found=False)

    by_ref = {i: c for i, c in enumerate(retrieved, 1)}
    sources = [
        Source(
            ref=c.ref,
            document_id=by_ref[c.ref].document_id,
            document_name=by_ref[c.ref].document_name,
            page_number=c.page_number,
            chunk_index=by_ref[c.ref].chunk_index,
            snippet=_snippet(c.text),
            relevance=round(1.0 - by_ref[c.ref].distance, 3),
        )
        for c in context
    ]

    if llm is None:
        answer = _extractive_answer(sources)
    else:
        answer = llm.chat(build_messages(question, context, history=history)).strip()
        if not answer:
            raise LLMResponseError("The language model returned an empty answer")
        if _is_refusal(answer):  # the model itself found the excerpts insufficient
            logger.info("RAG: model declined to answer (user_id=%s)", user.id)
            return RagAnswer(NOT_FOUND_MESSAGE, [], found=False)

    logger.info(
        "RAG answered: user_id=%s chunks=%d answer_chars=%d seconds=%.1f",
        user.id, len(sources), len(answer), time.monotonic() - started,
    )
    return RagAnswer(answer, sources, found=True)
