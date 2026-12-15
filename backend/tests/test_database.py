import pytest
from sqlalchemy.engine import URL

from app import database
from app.config import DEFAULT_DB_PATH, Settings


@pytest.mark.parametrize(
    "database_url",
    [
        "postgres://pooler.example.invalid:6543/app?sslmode=require",
        "postgresql://pooler.example.invalid:6543/app?sslmode=require",
    ],
)
def test_normalize_driverless_postgresql_url(database_url: str) -> None:
    url = database.normalize_database_url(database_url)

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "pooler.example.invalid"
    assert url.port == 6543
    assert url.database == "app"
    assert url.query == {"sslmode": "require"}


def test_postgresql_engine_disables_prepared_statements(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    engine_stub = object()

    def fake_create_engine(url: object, **kwargs: object) -> object:
        captured["url"] = url
        captured.update(kwargs)
        return engine_stub

    monkeypatch.setattr(database, "create_engine", fake_create_engine)

    engine = database.create_db_engine("postgres://pooler.example.invalid/app")

    assert engine is engine_stub
    normalized_url = captured["url"]
    assert isinstance(normalized_url, URL)
    assert normalized_url.drivername == "postgresql+psycopg"
    assert captured["connect_args"] == {"prepare_threshold": None}
    assert captured["pool_pre_ping"] is True


def test_sqlite_remains_the_default_database_url() -> None:
    assert Settings.model_fields["database_url"].default == f"sqlite:///{DEFAULT_DB_PATH}"


def test_sqlite_engine_retains_foreign_key_pragma() -> None:
    engine = database.create_db_engine("sqlite:///:memory:")
    try:
        assert engine.url.drivername == "sqlite"
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
    finally:
        engine.dispose()
