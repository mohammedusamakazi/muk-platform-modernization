"""Runtime configuration, read once from the environment."""

import os


def _sqlalchemy_url(url: str) -> str:
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def database_url() -> str:
    return _sqlalchemy_url(os.environ["DATABASE_URL"])


def source_database_url() -> str:
    """The monolith database, read by the one-time backfill only."""
    return _sqlalchemy_url(os.environ["SOURCE_DATABASE_URL"])


SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "orders")
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8080")
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "")
