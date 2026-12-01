import os

import pytest

if not os.getenv("DATABASE_URL"):
    pytest.skip(
        "DATABASE_URL is not set; CI provides a PostgreSQL service container",
        allow_module_level=True,
    )

from fastapi.testclient import TestClient  # noqa: E402

from app import catalog_client, db  # noqa: E402
from app.main import app  # noqa: E402

PRICES = {"NW-1001": 3400, "NW-1006": 2250, "NW-1011": 24900, "NW-1012": 5500}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def fresh_database(client):
    db.Base.metadata.drop_all(db.engine())
    db.Base.metadata.create_all(db.engine())


@pytest.fixture(autouse=True)
def catalog(monkeypatch):
    monkeypatch.setattr(
        catalog_client, "prices", lambda skus: {s: PRICES[s] for s in skus if s in PRICES}
    )
