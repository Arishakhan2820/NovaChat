"""FastAPI application entrypoint."""

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.exceptions import AppError
from app.middleware import UploadSizeLimitMiddleware
from app.routers import auth, chats, health
from app.services.auth_service import (
    purge_expired_guest_sessions,
    purge_expired_password_reset_tokens,
    purge_expired_refresh_tokens,
)
from app.utils.logging import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    init_db()
    if settings.uses_ephemeral_secret:
        logger.warning(
            "JWT_SECRET_KEY is not set: using a random key. Tokens become invalid on restart. "
            "Set JWT_SECRET_KEY in .env (required in production)."
        )
    with SessionLocal() as db:
        removed = purge_expired_refresh_tokens(db)
    logger.info("Purged %d expired refresh tokens", removed)
    with SessionLocal() as db:
        removed_reset_tokens = purge_expired_password_reset_tokens(db)
    logger.info("Purged %d expired password reset tokens", removed_reset_tokens)
    with SessionLocal() as db:
        removed_guests, guest_document_refs = purge_expired_guest_sessions(db)
    if settings.documents_enabled and removed_guests:
        from app.ml.retriever import get_vector_store

        vector_store = get_vector_store()
        for user_id, document_id in guest_document_refs:
            try:
                vector_store.delete_document(user_id=user_id, document_id=document_id)
            except Exception:
                logger.exception("Could not clean expired guest vectors: document_id=%s", document_id)
        logger.info("Purged %d expired guest sessions", removed_guests)
    if settings.documents_enabled:
        from app.services.document_service import cleanup_stale_temp_files

        stale = cleanup_stale_temp_files()
        if stale:
            logger.info("Removed %d stale temp upload files", stale)
        if settings.embedding_preload:
            threading.Thread(target=_warm_up_embedder, name="embedding-warmup", daemon=True).start()
    logger.info("%s v%s started (env=%s)", settings.app_name, settings.app_version, settings.environment)
    yield
    logger.info("%s shutting down", settings.app_name)


def _warm_up_embedder() -> None:
    try:
        from app.ml.embeddings import get_embedder

        get_embedder().warm_up()
    except Exception:
        logger.exception("Embedding model preload failed; it will be retried on first upload")


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's default 422 echoes the submitted value (`input`), which would send
    passwords back in error bodies. Return only where/what/why, never the input."""
    errors = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )
    cors_origins = list(settings.cors_origins)
    if settings.environment != "production":
        cors_origins.extend(
            origin
            for origin in ("http://localhost:5173", "http://127.0.0.1:5173")
            if origin not in cors_origins
        )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            settings.guest_session_header,
        ],
    )
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.include_router(health.router, prefix=settings.api_prefix)
    app.include_router(auth.router, prefix=settings.api_prefix)
    if settings.documents_enabled:
        from app.routers import documents

        app.include_router(documents.router, prefix=settings.api_prefix)
    app.include_router(chats.router, prefix=settings.api_prefix)
    if settings.documents_enabled:
        app.add_middleware(
            UploadSizeLimitMiddleware,
            upload_path=f"{settings.api_prefix}/documents/upload",
            max_file_bytes=settings.max_upload_bytes,
        )
    return app


app = create_app()
