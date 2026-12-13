"""Datetime helpers.

SQLite has no real timezone support: datetimes come back from the DB *naive*.
We always store UTC, so `ensure_aware` re-attaches UTC before comparing.
"""

from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
