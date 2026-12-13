"""Password hashing (bcrypt) and JWT helpers.

Design notes:
- bcrypt is used directly (passlib is unmaintained and breaks with bcrypt >= 4.1).
- bcrypt only reads the first 72 bytes, so longer passwords are rejected up front.
- JWT decoding pins the algorithm list and requires every claim we rely on,
  which blocks "alg: none" and algorithm-confusion attacks.
- Access and refresh tokens carry a `type` claim, so one can never be used as the other.
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Literal

import bcrypt
import jwt

from app.config import get_settings
from app.exceptions import InvalidTokenError
from app.utils.time import utcnow

TokenType = Literal["access", "refresh"]
MAX_PASSWORD_BYTES = 72
_REQUIRED_CLAIMS = ["exp", "iat", "sub", "jti", "type"]


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=get_settings().bcrypt_rounds)).decode("ascii")


def verify_password(password: str, hashed_password: str) -> bool:
    """Constant-time check. Never raises: malformed input simply returns False."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("ascii"))
    except (ValueError, TypeError):
        return False


@lru_cache
def dummy_hash() -> str:
    """A valid hash to verify against when the email is unknown.

    Doing the same bcrypt work for unknown emails keeps response times equal,
    so attackers cannot discover which emails are registered by timing.
    """
    return hash_password("not-a-real-password")


@dataclass(frozen=True)
class TokenPayload:
    subject: str
    token_type: TokenType
    jti: str
    expires_at: datetime


def _encode(subject: str, token_type: TokenType, lifetime: timedelta) -> tuple[str, TokenPayload]:
    settings = get_settings()
    now = utcnow()
    expires_at = now + lifetime
    jti = str(uuid.uuid4())
    token = jwt.encode(
        {"sub": subject, "type": token_type, "jti": jti, "iat": now, "exp": expires_at},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return token, TokenPayload(subject, token_type, jti, expires_at)


def create_access_token(user_id: str, expires_delta: timedelta | None = None) -> str:
    lifetime = expires_delta or timedelta(minutes=get_settings().access_token_expire_minutes)
    return _encode(user_id, "access", lifetime)[0]


def create_refresh_token(
    user_id: str, expires_delta: timedelta | None = None
) -> tuple[str, TokenPayload]:
    lifetime = expires_delta or timedelta(days=get_settings().refresh_token_expire_days)
    return _encode(user_id, "refresh", lifetime)


def decode_token(token: str, expected_type: TokenType) -> TokenPayload:
    """Verify signature, expiry, required claims and token type, or raise InvalidTokenError."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": _REQUIRED_CLAIMS},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError() from exc

    if claims["type"] != expected_type:
        raise InvalidTokenError()

    return TokenPayload(
        subject=claims["sub"],
        token_type=claims["type"],
        jti=claims["jti"],
        expires_at=datetime.fromtimestamp(claims["exp"], tz=timezone.utc),
    )


def hash_token(token: str) -> str:
    """SHA-256 hex digest. Fine without a salt because tokens are long and random."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
