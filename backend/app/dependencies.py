"""Shared FastAPI dependencies: current-user lookup and rate limiters."""

from typing import Annotated

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.exceptions import InvalidTokenError
from app.ml.embeddings import Embedder, get_embedder
from app.ml.retriever import VectorStore, get_vector_store
from app.models import User
from app.utils.rate_limit import RateLimiter
from app.utils.security import decode_token

_settings = get_settings()

# auto_error=False so a missing header goes through OUR 401 handler (consistent message).
_bearer_scheme = HTTPBearer(auto_error=False, description="Paste the access token from /auth/login")

login_rate_limit = RateLimiter(
    "login", _settings.rate_limit_login_max, _settings.rate_limit_login_window_seconds
)
register_rate_limit = RateLimiter(
    "register", _settings.rate_limit_register_max, _settings.rate_limit_register_window_seconds
)
refresh_rate_limit = RateLimiter(
    "refresh", _settings.rate_limit_refresh_max, _settings.rate_limit_refresh_window_seconds
)

guest_create_rate_limit = RateLimiter(
    "guest_create",
    _settings.rate_limit_guest_create_max,
    _settings.rate_limit_guest_create_window_seconds,
)
password_recovery_rate_limit = RateLimiter(
    "password_recovery",
    _settings.rate_limit_password_recovery_max,
    _settings.rate_limit_password_recovery_window_seconds,
)


upload_rate_limit = RateLimiter(
    "upload", _settings.rate_limit_upload_max, _settings.rate_limit_upload_window_seconds
)


chat_rate_limit = RateLimiter(
    "chat", _settings.rate_limit_chat_max, _settings.rate_limit_chat_window_seconds
)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve the authenticated user from the Bearer access token, or raise 401.

    The user is re-loaded from the DB on every request, so deleting or deactivating
    a user takes effect immediately instead of waiting for the token to expire.
    """
    if credentials is None:
        raise InvalidTokenError()
    payload = decode_token(credentials.credentials, "access")
    user = db.get(User, payload.subject)
    if user is None or not user.is_active:
        raise InvalidTokenError()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def enforce_upload_rate_limit(current_user: CurrentUser) -> None:
    """Per-USER upload limit (embedding is the expensive part, so limit by account, not IP)."""
    upload_rate_limit.check(current_user.id)


def enforce_chat_rate_limit(current_user: CurrentUser) -> None:
    """Per-USER limit on questions (each one costs an embedding plus a slow LLM call)."""
    chat_rate_limit.check(current_user.id)


def get_guest_session(
    db: Annotated[Session, Depends(get_db)],
    guest_session_id: Annotated[str | None, Header(alias=_settings.guest_session_header)] = None,
) -> User:
    if not guest_session_id:
        raise InvalidTokenError()
    from app.services import auth_service

    return auth_service.get_guest_user(db, guest_session_id)


def get_chat_embedder() -> Embedder | None:
    if not get_settings().documents_enabled:
        return None
    return get_embedder()


def get_chat_vector_store() -> VectorStore | None:
    if not get_settings().documents_enabled:
        return None
    return get_vector_store()


GuestUser = Annotated[User, Depends(get_guest_session)]


def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
    guest_session_id: Annotated[str | None, Header(alias=_settings.guest_session_header)] = None,
) -> User:
    if credentials is not None:
        payload = decode_token(credentials.credentials, "access")
        user = db.get(User, payload.subject)
        if user is None or not user.is_active:
            raise InvalidTokenError()
        return user
    if guest_session_id:
        from app.services import auth_service

        return auth_service.get_guest_user(db, guest_session_id)
    raise InvalidTokenError()


Principal = Annotated[User, Depends(get_current_principal)]


def enforce_upload_for_principal(principal: Principal) -> None:
    upload_rate_limit.check(principal.id)


def enforce_chat_for_principal(principal: Principal) -> None:
    chat_rate_limit.check(principal.id)
