import pytest
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, DocumentStatus, PasswordResetToken, RefreshToken, User
from app.services import auth_service
from app.utils.security import hash_token
from app.utils.time import ensure_aware, utcnow
from tests.conftest import (
    USER_EMAIL,
    USER_PASSWORD,
    bearer,
    login,
    register,
)


def guest_headers(client: TestClient) -> dict[str, str]:
    response = client.post("/api/auth/guest")
    assert response.status_code == 201
    token = response.json()["guest_session_id"]
    assert len(token) >= 32
    return {"X-Guest-Session-Id": token}


def test_guest_chat_isolation(client: TestClient) -> None:
    guest_a = guest_headers(client)
    guest_b = guest_headers(client)

    created = client.post("/api/chats", headers=guest_a, json={"title": "Guest A"})
    assert created.status_code == 201
    chat_id = created.json()["id"]

    assert client.get(f"/api/chats/{chat_id}", headers=guest_b).status_code == 404
    assert client.get("/api/chats", headers=guest_a).json()["total"] == 1
    assert client.get("/api/chats", headers=guest_b).json()["total"] == 0


def test_guest_cannot_use_authenticated_user_routes(client: TestClient) -> None:
    guest = guest_headers(client)
    assert client.get("/api/auth/me", headers=guest).status_code == 401


def test_cors_preflight_allows_guest_session_header(client: TestClient) -> None:
    response = client.options(
        "/api/chats",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-guest-session-id",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "x-guest-session-id" in response.headers["access-control-allow-headers"].lower()


def test_guest_document_isolation(
    client: TestClient, db_session: Session
) -> None:
    guest_a = guest_headers(client)
    guest_b = guest_headers(client)
    session_a = db_session.scalar(select(auth_service.GuestSession).where(
        auth_service.GuestSession.token_hash == hash_token(guest_a["X-Guest-Session-Id"])
    ))
    assert session_a is not None
    document = Document(
        user_id=session_a.user_id,
        filename="guest-only.pdf",
        file_size_bytes=100,
        page_count=1,
        chunk_count=1,
        status=DocumentStatus.READY.value,
    )
    db_session.add(document)
    db_session.commit()

    assert client.get("/api/documents", headers=guest_a).json()[0]["id"] == document.id
    assert client.get("/api/documents", headers=guest_b).json() == []
    assert client.get(f"/api/documents/{document.id}", headers=guest_b).status_code == 404


def test_invalid_expired_guest_session_rejected(
    client: TestClient, db_session: Session
) -> None:
    assert client.get("/api/chats", headers={"X-Guest-Session-Id": "invalid"}).status_code == 401

    guest = guest_headers(client)
    response = client.get("/api/chats", headers=guest)
    assert response.status_code == 200
    session = db_session.scalar(select(auth_service.GuestSession))
    assert session is not None
    session.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert client.get("/api/chats", headers=guest).status_code == 401


def test_password_recovery_is_generic_and_stores_only_hash(
    client: TestClient, db_session: Session
) -> None:
    assert register(client).status_code == 201
    unknown = client.post("/api/auth/password-recovery", json={"email": "nobody@example.com"})
    known = client.post("/api/auth/password-recovery", json={"email": USER_EMAIL})
    assert unknown.status_code == known.status_code == 200
    assert unknown.json() == known.json()

    record = db_session.scalar(select(PasswordResetToken))
    assert record is not None
    assert len(record.token_hash) == 64
    assert record.consumed_at is None
    assert ensure_aware(record.expires_at) > utcnow()


def test_password_reset_is_single_use_and_revokes_refresh(
    client: TestClient, db_session: Session
) -> None:
    assert register(client).status_code == 201
    login_response = login(client)
    assert login_response.status_code == 200
    assert db_session.scalar(select(RefreshToken)) is not None

    assert client.post(
        "/api/auth/password-recovery", json={"email": USER_EMAIL}
    ).status_code == 200
    record = db_session.scalar(select(PasswordResetToken))
    assert record is not None

    # Generate the exact reset credential at the service boundary for this test.
    raw_token = auth_service.secrets.token_urlsafe(32)
    record.token_hash = hash_token(raw_token)
    record.expires_at = utcnow() + timedelta(minutes=20)
    db_session.commit()

    reset = client.post(
        "/api/auth/password-reset",
        json={"token": raw_token, "password": "NewStrongPass2"},
    )
    assert reset.status_code == 200
    old_refresh_records = db_session.scalars(select(RefreshToken)).all()
    assert old_refresh_records
    assert all(record.revoked_at is not None for record in old_refresh_records)
    assert login(client, password="NewStrongPass2").status_code == 200
    assert login(client, password=USER_PASSWORD).status_code == 401

    replay = client.post(
        "/api/auth/password-reset",
        json={"token": raw_token, "password": "AnotherStrong3"},
    )
    assert replay.status_code == 400


def test_password_reset_rejects_expired_token(
    client: TestClient, db_session: Session
) -> None:
    assert register(client).status_code == 201
    user = db_session.scalar(select(User).where(User.email == USER_EMAIL))
    raw_token = auth_service.secrets.token_urlsafe(32)
    db_session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=utcnow() - timedelta(seconds=1),
        )
    )
    db_session.commit()

    response = client.post(
        "/api/auth/password-reset",
        json={"token": raw_token, "password": "ValidPassw0rd"},
    )
    assert response.status_code == 400


def test_password_recovery_email_failure_is_reported_and_token_is_removed(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert register(client).status_code == 201

    class FailingProvider:
        def send_password_reset(self, recipient: str, reset_url: str) -> None:
            del recipient, reset_url
            from app.exceptions import EmailDeliveryError

            raise EmailDeliveryError()

    monkeypatch.setattr(auth_service, "get_email_provider", lambda: FailingProvider())
    response = client.post(
        "/api/auth/password-recovery",
        json={"email": USER_EMAIL},
    )
    assert response.status_code == 503
    assert db_session.scalar(select(PasswordResetToken)) is None
