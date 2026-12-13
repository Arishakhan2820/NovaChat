"""Authentication business logic (no HTTP concerns here)."""

import logging
import math
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.exceptions import (
    AccountLockedError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidTokenError,
)
from app.models import Document, GuestSession, PasswordResetToken, RefreshToken, User, new_id
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    dummy_hash,
    hash_password,
    hash_token,
    verify_password,
)
from app.exceptions import InvalidResetTokenError
from app.services.email_service import get_email_provider
from app.utils.time import ensure_aware, utcnow

# Logging policy: user ids only. Never emails, passwords, or tokens.
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))


def register_user(db: Session, email: str, password: str) -> User:
    email = normalize_email(email)
    if get_user_by_email(db, email) is not None:
        raise EmailAlreadyRegisteredError()

    user = User(email=email, hashed_password=hash_password(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # two simultaneous registrations of the same email
        db.rollback()
        raise EmailAlreadyRegisteredError() from None

    logger.info("User registered: user_id=%s", user.id)
    return user


def _record_failed_login(db: Session, user: User, now: datetime, settings: Settings) -> None:
    user.failed_login_attempts += 1
    if user.failed_login_attempts >= settings.max_failed_login_attempts:
        user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
        user.failed_login_attempts = 0
        logger.warning("Account temporarily locked after failed logins: user_id=%s", user.id)
    db.commit()


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Return the user for valid credentials, otherwise raise a *generic* error.

    - Unknown email and wrong password are indistinguishable (same error, same timing).
    - After N consecutive failures the account is locked for a while; while locked,
      even the correct password is rejected without being checked.
    """
    settings = get_settings()
    user = get_user_by_email(db, email)

    if user is None:
        verify_password(password, dummy_hash())  # equalise timing
        raise InvalidCredentialsError()

    now = utcnow()
    if user.locked_until is not None:
        locked_until = ensure_aware(user.locked_until)
        if locked_until > now:
            raise AccountLockedError(retry_after=math.ceil((locked_until - now).total_seconds()))

    password_ok = verify_password(password, user.hashed_password)
    if not user.is_active:
        raise InvalidCredentialsError()
    if not password_ok:
        _record_failed_login(db, user, now, settings)
        raise InvalidCredentialsError()

    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    return user


def issue_token_pair(db: Session, user: User) -> TokenPair:
    """Create an access token and a refresh token; persist only the refresh token's hash."""
    settings = get_settings()
    access_token = create_access_token(user.id)
    refresh_token, payload = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            id=payload.jti,
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=payload.expires_at,
        )
    )
    db.commit()
    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


def _revoke_all_for_user(db: Session, user_id: str, now: datetime) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()


def rotate_refresh_token(db: Session, refresh_token: str) -> tuple[User, TokenPair]:
    """Exchange a valid refresh token for a new pair; the old token becomes unusable.

    If an already-used (revoked) token shows up again it was probably stolen, so every
    refresh token of that user is revoked, forcing a fresh login.
    """
    decode_token(refresh_token, "refresh")  # signature, expiry, type
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
    if record is None:
        raise InvalidTokenError()

    now = utcnow()
    if record.revoked_at is not None:
        _revoke_all_for_user(db, record.user_id, now)
        logger.warning("Refresh token reuse detected, sessions revoked: user_id=%s", record.user_id)
        raise InvalidTokenError()
    if ensure_aware(record.expires_at) <= now:
        raise InvalidTokenError()

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise InvalidTokenError()

    record.revoked_at = now
    return user, issue_token_pair(db, user)  # one commit: revoke old + store new


def revoke_refresh_token(db: Session, refresh_token: str) -> None:
    """Logout. Idempotent: unknown or already revoked tokens are silently ignored."""
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
    if record is not None and record.revoked_at is None:
        record.revoked_at = utcnow()
        db.commit()


def purge_expired_refresh_tokens(db: Session) -> int:
    """Delete expired refresh-token rows so the table does not grow forever."""
    result = db.execute(delete(RefreshToken).where(RefreshToken.expires_at < utcnow()))
    db.commit()
    return result.rowcount or 0


def create_guest_session(db: Session) -> tuple[GuestSession, User, str]:
    """Create an isolated temporary pseudo-user and a random guest credential."""
    settings = get_settings()
    raw_token = secrets.token_urlsafe(32)
    guest_user = User(
        email=f"guest-{secrets.token_hex(16)}@guest.local",
        hashed_password=hash_password(secrets.token_urlsafe(48)),
        is_active=True,
    )
    db.add(guest_user)
    db.flush()
    expires_at = utcnow() + timedelta(hours=settings.guest_session_expire_hours)
    session = GuestSession(
        id=new_id(),
        user_id=guest_user.id,
        token_hash=hash_token(raw_token),
        expires_at=expires_at,
    )
    db.add(session)
    db.commit()
    return session, guest_user, raw_token


def get_guest_user(db: Session, raw_token: str) -> User:
    record = db.scalar(
        select(GuestSession).where(GuestSession.token_hash == hash_token(raw_token))
    )
    now = utcnow()
    if record is None or record.revoked_at is not None or ensure_aware(record.expires_at) <= now:
        raise InvalidTokenError()
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise InvalidTokenError()
    return user


def revoke_guest_session(db: Session, raw_token: str) -> None:
    record = db.scalar(
        select(GuestSession).where(GuestSession.token_hash == hash_token(raw_token))
    )
    if record is None:
        return
    record.revoked_at = utcnow()
    db.commit()


def delete_guest_session(db: Session, raw_token: str) -> tuple[int, list[tuple[str, str]]]:
    record = db.scalar(
        select(GuestSession).where(GuestSession.token_hash == hash_token(raw_token))
    )
    if record is None:
        return 0, []
    user = db.get(User, record.user_id)
    document_refs = [
        (record.user_id, row.id)
        for row in db.scalars(select(Document).where(Document.user_id == record.user_id))
    ] if user is not None else []
    if user is not None:
        db.delete(user)
    else:
        db.delete(record)
    db.commit()
    return len(document_refs), document_refs


def purge_expired_guest_sessions(db: Session) -> tuple[int, list[tuple[str, str]]]:
    now = utcnow()
    records = list(
        db.scalars(select(GuestSession).where(GuestSession.expires_at <= now))
    )
    document_refs: list[tuple[str, str]] = []
    removed = 0
    for record in records:
        document_ids = list(
            db.scalars(select(Document).where(Document.user_id == record.user_id))
        )
        for document in document_ids:
            document_refs.append((record.user_id, document.id))
        user = db.get(User, record.user_id)
        if user is not None:
            db.delete(user)
        else:
            db.delete(record)
        removed += 1
    db.commit()
    return removed, document_refs


def purge_expired_password_reset_tokens(db: Session) -> int:
    now = utcnow()
    result = db.execute(
        delete(PasswordResetToken).where(PasswordResetToken.expires_at < now)
    )
    db.commit()
    return result.rowcount or 0


def request_password_reset(db: Session, email: str) -> None:
    """Create and deliver a reset token without revealing account existence."""
    normalized = normalize_email(email)
    user = get_user_by_email(db, normalized)
    if user is None:
        verify_password(secrets.token_urlsafe(32), dummy_hash())
        return

    now = utcnow()
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    settings = get_settings()
    reset_record = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=now + timedelta(minutes=settings.password_reset_expire_minutes),
    )
    db.add(reset_record)
    db.commit()

    reset_url = settings.password_reset_url.replace("{token}", raw_token)
    try:
        get_email_provider().send_password_reset(user.email, reset_url)
    except Exception:
        db.delete(reset_record)
        db.commit()
        raise


def reset_password(db: Session, raw_token: str, new_password: str) -> User:
    now = utcnow()
    record = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_token(raw_token)
        )
    )
    if record is None or record.consumed_at is not None:
        raise InvalidResetTokenError()
    if ensure_aware(record.expires_at) <= now:
        raise InvalidResetTokenError()

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise InvalidResetTokenError()

    consumed = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.id == record.id,
            PasswordResetToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    if consumed.rowcount != 1:
        db.rollback()
        raise InvalidResetTokenError()

    user.hashed_password = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()
    logger.info("Password reset completed: user_id=%s", user.id)
    return user
