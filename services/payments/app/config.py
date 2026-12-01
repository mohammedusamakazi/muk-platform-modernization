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


SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "payments")
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "")
LEGACYPAY_URL = os.getenv("LEGACYPAY_URL", "http://legacypay:8000")
LEGACYPAY_MERCHANT_ID = os.getenv("LEGACYPAY_MERCHANT_ID", "NWG-0001")
