"""Runtime configuration, read once from the environment."""

import os


def database_url() -> str:
    """Return a SQLAlchemy URL for the psycopg 3 driver.

    CloudNativePG publishes a plain ``postgresql://`` URI in the ``<cluster>-app`` secret.
    """
    url = os.environ["DATABASE_URL"]
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "monolith")
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8080")
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "")
LEGACYPAY_URL = os.getenv("LEGACYPAY_URL", "http://legacypay:8000")
LEGACYPAY_MERCHANT_ID = os.getenv("LEGACYPAY_MERCHANT_ID", "NWG-0001")
