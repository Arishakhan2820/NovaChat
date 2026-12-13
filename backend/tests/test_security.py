from datetime import timedelta

import jwt
import pytest

from app.config import get_settings
from app.exceptions import InvalidTokenError
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)


def test_password_is_hashed_not_stored_plain() -> None:
    hashed = hash_password("Str0ngPassw0rd")
    assert hashed != "Str0ngPassw0rd"
    assert hashed.startswith("$2")  # bcrypt
    assert verify_password("Str0ngPassw0rd", hashed)
    assert not verify_password("wrong-password1", hashed)


def test_same_password_gets_different_salts() -> None:
    assert hash_password("Str0ngPassw0rd") != hash_password("Str0ngPassw0rd")


def test_verify_never_raises_on_bad_input() -> None:
    assert verify_password("x", "not-a-bcrypt-hash") is False
    assert verify_password("a" * 100, hash_password("Str0ngPassw0rd")) is False  # > 72 bytes


def test_hash_rejects_passwords_over_72_bytes() -> None:
    with pytest.raises(ValueError):
        hash_password("a1" * 40)


def test_access_token_roundtrip() -> None:
    payload = decode_token(create_access_token("user-1"), "access")
    assert payload.subject == "user-1"
    assert payload.token_type == "access"


def test_token_types_are_not_interchangeable() -> None:
    refresh, _ = create_refresh_token("user-1")
    with pytest.raises(InvalidTokenError):
        decode_token(refresh, "access")
    with pytest.raises(InvalidTokenError):
        decode_token(create_access_token("user-1"), "refresh")


def test_expired_token_rejected() -> None:
    token = create_access_token("user-1", expires_delta=timedelta(seconds=-5))
    with pytest.raises(InvalidTokenError):
        decode_token(token, "access")


def test_tampered_token_rejected() -> None:
    token = create_access_token("user-1")
    head, body, signature = token.split(".")
    with pytest.raises(InvalidTokenError):
        decode_token(f"{head}.{body}.{signature[:-3]}abc", "access")


def test_token_signed_with_other_secret_rejected() -> None:
    forged = jwt.encode(
        {"sub": "user-1", "type": "access", "jti": "x", "iat": 1, "exp": 4102444800},
        "another-secret-another-secret-another-secret",
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        decode_token(forged, "access")


def test_alg_none_token_rejected() -> None:
    forged = jwt.encode(
        {"sub": "user-1", "type": "access", "jti": "x", "iat": 1, "exp": 4102444800},
        key="",
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        decode_token(forged, "access")


def test_token_missing_required_claims_rejected() -> None:
    incomplete = jwt.encode({"sub": "user-1"}, get_settings().jwt_secret_key, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_token(incomplete, "access")


def test_hash_token_is_deterministic_sha256() -> None:
    assert hash_token("abc") == hash_token("abc")
    assert len(hash_token("abc")) == 64
