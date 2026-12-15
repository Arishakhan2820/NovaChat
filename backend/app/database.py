"""SQLAlchemy engine, session factory, and declarative base."""

import logging
from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def normalize_database_url(database_url: str) -> URL:
    """Select Psycopg 3 for driver-less PostgreSQL URLs."""
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        return url.set(drivername="postgresql+psycopg")
    return url


def create_db_engine(database_url: str) -> Engine:
    """Build an engine. SQLite gets the settings it needs to behave well."""
    url = normalize_database_url(database_url)
    is_sqlite = url.get_backend_name() == "sqlite"

    if is_sqlite and url.database and url.database != ":memory:":
        # Make sure the folder for the .db file exists.
        Path(url.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    connect_args: dict[str, Any] = {}
    if is_sqlite:
        connect_args["check_same_thread"] = False
    elif url.drivername == "postgresql+psycopg":
        # Transaction poolers can route a client connection to different server sessions.
        connect_args["prepare_threshold"] = None

    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)

    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")  # SQLite ignores FKs by default!
            cursor.execute("PRAGMA journal_mode=WAL")  # better read/write concurrency
            cursor.close()

    return engine


engine: Engine = create_db_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: one DB session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables that do not exist yet."""
    from app import models  # noqa: F401  (import registers models on Base.metadata)

    Base.metadata.create_all(bind=engine)
    logger.info("Database initialised")
