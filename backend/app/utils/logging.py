"""Logging setup.

Policy: log events and identifiers (e.g. user id, document id), never
passwords, tokens, document text, or user questions.
"""

import logging

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging once; safe to call repeatedly."""
    logging.basicConfig(level=level, format=_LOG_FORMAT, force=True)
    # Keep third-party libraries quiet unless we are debugging.
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.INFO if level == "DEBUG" else logging.WARNING
    )
