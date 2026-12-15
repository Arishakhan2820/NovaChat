"""Authentication endpoints: register, login, refresh, logout, me."""

import logging

from fastapi import APIRouter, Cookie, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import (
    CurrentUser,
    login_rate_limit,
    refresh_rate_limit,
    register_rate_limit,
    guest_create_rate_limit,
    password_recovery_rate_limit,
)
from app.exceptions import InvalidTokenError
from app.models import User
from app.schemas import (
    GuestSessionResponse,
    LoginRequest,
    PasswordRecoveryRequest,
    PasswordRecoveryResponse,
    PasswordResetRequest,
    PasswordResetResponse,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services import auth_service
from app.ml.retriever import VectorStore, get_vector_store

settings = get_settings()
router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _set_refresh_cookie(response: Response, token: str) -> None:
    """HttpOnly (JS cannot read it), path-scoped to /auth, SameSite against CSRF."""
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=token,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=settings.refresh_cookie_path,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=settings.refresh_cookie_path,
    )


def _guest_vector_store() -> VectorStore | None:
    if not settings.documents_enabled:
        return None
    return get_vector_store()


def _token_response(response: Response, pair: auth_service.TokenPair) -> TokenResponse:
    _set_refresh_cookie(response, pair.refresh_token)
    response.headers["Cache-Control"] = "no-store"  # never cache tokens
    return TokenResponse(access_token=pair.access_token, expires_in=pair.expires_in)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(register_rate_limit)],
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> User:
    return auth_service.register_user(db, payload.email, payload.password)


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(login_rate_limit)])
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    """Returns the access token in JSON and sets the refresh token as an HttpOnly cookie."""
    user = auth_service.authenticate_user(db, payload.email, payload.password)
    return _token_response(response, auth_service.issue_token_pair(db, user))


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(refresh_rate_limit)])
def refresh(
    response: Response,
    db: Session = Depends(get_db),
    refresh_token: str | None = Cookie(default=None, alias=settings.refresh_cookie_name),
) -> TokenResponse:
    """Rotate the refresh cookie and return a new access token."""
    if not refresh_token:
        raise InvalidTokenError()
    _user, pair = auth_service.rotate_refresh_token(db, refresh_token)
    return _token_response(response, pair)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: Session = Depends(get_db),
    refresh_token: str | None = Cookie(default=None, alias=settings.refresh_cookie_name),
) -> None:
    """Revoke the refresh token server-side and clear the cookie. Always succeeds."""
    if refresh_token:
        auth_service.revoke_refresh_token(db, refresh_token)
    _clear_refresh_cookie(response)


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: CurrentUser) -> User:
    """Protected route example: requires a valid access token."""
    return current_user


@router.post(
    "/guest",
    response_model=GuestSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(guest_create_rate_limit)],
)
def create_guest_session(db: Session = Depends(get_db)) -> GuestSessionResponse:
    session, _user, raw_token = auth_service.create_guest_session(db)
    return GuestSessionResponse(
        guest_session_id=raw_token,
        expires_in=settings.guest_session_expire_hours * 3600,
    )


@router.delete("/guest", status_code=status.HTTP_204_NO_CONTENT)
def delete_guest_session(
    response: Response,
    db: Session = Depends(get_db),
    vector_store: VectorStore | None = Depends(_guest_vector_store),
    guest_session_id: str | None = Header(default=None, alias=settings.guest_session_header),
) -> None:
    del response
    if guest_session_id:
        _count, document_refs = auth_service.delete_guest_session(db, guest_session_id)
        if vector_store is not None:
            for user_id, document_id in document_refs:
                try:
                    vector_store.delete_document(user_id=user_id, document_id=document_id)
                except Exception:
                    logger.exception(
                        "Could not clean guest document vectors: document_id=%s",
                        document_id,
                    )


@router.post(
    "/password-recovery",
    response_model=PasswordRecoveryResponse,
    dependencies=[Depends(password_recovery_rate_limit)],
)
def password_recovery(payload: PasswordRecoveryRequest, db: Session = Depends(get_db)) -> PasswordRecoveryResponse:
    auth_service.request_password_reset(db, payload.email)
    return PasswordRecoveryResponse()


@router.post("/password-reset", response_model=PasswordResetResponse)
def password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)) -> PasswordResetResponse:
    auth_service.reset_password(db, payload.token, payload.password)
    return PasswordResetResponse()
