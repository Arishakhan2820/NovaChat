from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RefreshToken, User
from app.services import auth_service
from app.utils.time import utcnow


def test_purge_removes_only_expired_tokens(db_session: Session) -> None:
    user = User(email="p@example.com", hashed_password="x")
    db_session.add(user)
    db_session.flush()
    now = utcnow()
    db_session.add_all([
        RefreshToken(id="old", user_id=user.id, token_hash="a" * 64, expires_at=now - timedelta(days=1)),
        RefreshToken(id="new", user_id=user.id, token_hash="b" * 64, expires_at=now + timedelta(days=1)),
    ])
    db_session.commit()

    assert auth_service.purge_expired_refresh_tokens(db_session) == 1
    assert [t.id for t in db_session.scalars(select(RefreshToken))] == ["new"]


def test_deleting_user_deletes_refresh_tokens(db_session: Session) -> None:
    user = auth_service.register_user(db_session, "q@example.com", "Str0ngPassw0rd")
    auth_service.issue_token_pair(db_session, user)
    assert db_session.scalars(select(RefreshToken)).all()

    db_session.delete(user)
    db_session.commit()
    assert db_session.scalars(select(RefreshToken)).all() == []
