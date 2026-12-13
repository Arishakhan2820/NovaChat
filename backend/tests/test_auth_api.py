from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RefreshToken, User
from app.utils.security import create_access_token, create_refresh_token
from app.utils.time import ensure_aware, utcnow
from tests.conftest import (
    REFRESH_COOKIE,
    USER_EMAIL,
    USER_PASSWORD,
    bearer,
    login,
    register,
    set_refresh_cookie,
)

# ----------------------------- register -----------------------------


def test_register_success_never_returns_password_or_hash(
    client: TestClient, db_session: Session
) -> None:
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "created_at"}
    assert body["email"] == USER_EMAIL
    assert USER_PASSWORD not in response.text
    assert "hash" not in response.text.lower()

    stored = db_session.scalar(select(User).where(User.email == USER_EMAIL))
    assert stored is not None
    assert stored.hashed_password != USER_PASSWORD
    assert stored.hashed_password.startswith("$2")


def test_register_normalizes_email_and_rejects_duplicates(client: TestClient) -> None:
    assert register(client, "Alice@Example.COM").json()["email"] == "alice@example.com"
    duplicate = register(client, "ALICE@example.com")
    assert duplicate.status_code == 409


@pytest.mark.parametrize(
    "password",
    ["short1", "onlyletterslong", "12345678901", "a1" * 40],
    ids=["too-short", "no-digit", "no-letter", "over-72-bytes"],
)
def test_register_rejects_weak_passwords_without_echoing_them(
    client: TestClient, password: str
) -> None:
    response = register(client, password=password)
    assert response.status_code == 422
    assert password not in response.text  # 422 body must not echo the secret


def test_register_rejects_invalid_email(client: TestClient) -> None:
    assert register(client, email="not-an-email").status_code == 422


def test_register_is_rate_limited(client: TestClient) -> None:
    for i in range(5):
        assert register(client, email=f"user{i}@example.com").status_code == 201
    blocked = register(client, email="user99@example.com")
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


# ----------------------------- login -----------------------------


def test_login_success_sets_httponly_refresh_cookie(
    client: TestClient, registered_user: dict
) -> None:
    response = login(client)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["expires_in"] == 15 * 60
    assert "refresh" not in response.text  # refresh token never in the JSON body
    assert response.headers["Cache-Control"] == "no-store"

    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{REFRESH_COOKIE}=")
    assert "HttpOnly" in cookie
    assert "Path=/api/auth" in cookie
    assert "SameSite=lax" in cookie


def test_login_failures_are_indistinguishable(client: TestClient, registered_user: dict) -> None:
    wrong_password = login(client, password="Wrong-password1")
    unknown_email = login(client, email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_account_locks_after_repeated_failures(
    client: TestClient, registered_user: dict, db_session: Session
) -> None:
    for _ in range(5):
        assert login(client, password="Wrong-password1").status_code == 401

    locked = login(client)  # even the CORRECT password is refused while locked
    assert locked.status_code == 429
    assert int(locked.headers["Retry-After"]) > 0
    assert "access_token" not in locked.text


def test_lock_expires(client: TestClient, registered_user: dict, db_session: Session) -> None:
    for _ in range(5):
        login(client, password="Wrong-password1")
    assert login(client).status_code == 429

    user = db_session.scalar(select(User).where(User.email == USER_EMAIL))
    user.locked_until = utcnow() - timedelta(seconds=1)
    db_session.commit()

    assert login(client).status_code == 200


def test_successful_login_resets_failure_counter(
    client: TestClient, registered_user: dict, db_session: Session
) -> None:
    for _ in range(3):
        login(client, password="Wrong-password1")
    assert login(client).status_code == 200

    db_session.expire_all()
    user = db_session.scalar(select(User).where(User.email == USER_EMAIL))
    assert user.failed_login_attempts == 0
    for _ in range(4):  # would lock if the counter had not been reset
        assert login(client, password="Wrong-password1").status_code == 401


def test_inactive_user_cannot_login(
    client: TestClient, registered_user: dict, db_session: Session
) -> None:
    user = db_session.scalar(select(User).where(User.email == USER_EMAIL))
    user.is_active = False
    db_session.commit()
    assert login(client).status_code == 401


def test_login_is_rate_limited_per_ip(client: TestClient) -> None:
    for i in range(10):
        assert login(client, email=f"ghost{i}@example.com").status_code == 401
    blocked = login(client, email="ghost99@example.com")
    assert blocked.status_code == 429


# ----------------------------- protected route (/me) -----------------------------


def test_me_with_valid_token(client: TestClient, access_token: str) -> None:
    response = client.get("/api/auth/me", headers=bearer(access_token))
    assert response.status_code == 200
    assert response.json()["email"] == USER_EMAIL
    assert "hashed_password" not in response.json()


def test_me_without_token_is_401(client: TestClient) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("token", ["garbage", "a.b.c", ""])
def test_me_with_malformed_token_is_401(client: TestClient, token: str) -> None:
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_me_with_expired_token_is_401(client: TestClient, registered_user: dict) -> None:
    token = create_access_token(registered_user["id"], expires_delta=timedelta(seconds=-1))
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(
    client: TestClient, registered_user: dict
) -> None:
    refresh_token, _ = create_refresh_token(registered_user["id"])
    assert client.get("/api/auth/me", headers=bearer(refresh_token)).status_code == 401


def test_token_of_deleted_user_is_rejected(
    client: TestClient, access_token: str, db_session: Session
) -> None:
    db_session.delete(db_session.scalar(select(User).where(User.email == USER_EMAIL)))
    db_session.commit()
    assert client.get("/api/auth/me", headers=bearer(access_token)).status_code == 401


def test_token_of_deactivated_user_is_rejected(
    client: TestClient, access_token: str, db_session: Session
) -> None:
    user = db_session.scalar(select(User).where(User.email == USER_EMAIL))
    user.is_active = False
    db_session.commit()
    assert client.get("/api/auth/me", headers=bearer(access_token)).status_code == 401


# ----------------------------- refresh / logout -----------------------------


def test_refresh_token_is_stored_hashed(
    client: TestClient, registered_user: dict, db_session: Session
) -> None:
    login(client)
    raw_token = client.cookies.get(REFRESH_COOKIE)
    record = db_session.scalar(select(RefreshToken))
    assert record is not None
    assert record.token_hash != raw_token
    assert len(record.token_hash) == 64
    assert raw_token not in record.token_hash


def test_refresh_rotates_token_and_issues_new_access_token(
    client: TestClient, registered_user: dict
) -> None:
    login(client)
    old_cookie = client.cookies.get(REFRESH_COOKIE)

    response = client.post("/api/auth/refresh")
    assert response.status_code == 200
    new_access = response.json()["access_token"]
    assert client.cookies.get(REFRESH_COOKIE) != old_cookie  # rotated
    assert client.get("/api/auth/me", headers=bearer(new_access)).status_code == 200


def test_reusing_an_old_refresh_token_revokes_the_whole_session(
    client: TestClient, registered_user: dict, db_session: Session
) -> None:
    login(client)
    old_cookie = client.cookies.get(REFRESH_COOKIE)
    assert client.post("/api/auth/refresh").status_code == 200
    newest_cookie = client.cookies.get(REFRESH_COOKIE)

    # An attacker replays the already-used token...
    set_refresh_cookie(client, old_cookie)
    assert client.post("/api/auth/refresh").status_code == 401

    # ...which also kills the legitimate newer token.
    set_refresh_cookie(client, newest_cookie)
    assert client.post("/api/auth/refresh").status_code == 401
    db_session.expire_all()
    assert all(r.revoked_at is not None for r in db_session.scalars(select(RefreshToken)))


def test_refresh_without_cookie_is_401(client: TestClient) -> None:
    assert client.post("/api/auth/refresh").status_code == 401


def test_access_token_in_refresh_cookie_is_rejected(
    client: TestClient, registered_user: dict
) -> None:
    set_refresh_cookie(client, create_access_token(registered_user["id"]))
    assert client.post("/api/auth/refresh").status_code == 401


def test_logout_revokes_refresh_token_and_clears_cookie(
    client: TestClient, registered_user: dict
) -> None:
    login(client)
    stolen_copy = client.cookies.get(REFRESH_COOKIE)

    response = client.post("/api/auth/logout")
    assert response.status_code == 204
    assert f"{REFRESH_COOKIE}=" in response.headers["set-cookie"]
    assert "Max-Age=0" in response.headers["set-cookie"]

    set_refresh_cookie(client, stolen_copy)
    assert client.post("/api/auth/refresh").status_code == 401


def test_logout_is_idempotent_without_cookie(client: TestClient) -> None:
    assert client.post("/api/auth/logout").status_code == 204


def test_expired_refresh_token_in_db_is_rejected(
    client: TestClient, registered_user: dict, db_session: Session
) -> None:
    login(client)
    record = db_session.scalar(select(RefreshToken))
    record.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert client.post("/api/auth/refresh").status_code == 401


def test_naive_datetimes_from_sqlite_are_handled(db_session: Session, registered_user: dict) -> None:
    user = db_session.scalar(select(User))
    user.locked_until = utcnow() + timedelta(minutes=5)
    db_session.commit()
    db_session.expire_all()
    reloaded = db_session.scalar(select(User))
    assert ensure_aware(reloaded.locked_until) > utcnow()
