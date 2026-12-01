import os

import pytest

if not os.getenv("DATABASE_URL"):
    pytest.skip(
        "DATABASE_URL is not set; CI provides a PostgreSQL service container",
        allow_module_level=True,
    )

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.acl import legacypay  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def fresh_database(client):
    db.Base.metadata.drop_all(db.engine())
    db.Base.metadata.create_all(db.engine())


@pytest.fixture
def gateway(monkeypatch):
    """Replace the LegacyPay ACL with a stub. Set ``gateway.code`` to a legacy code."""
    calls = []

    def fake_charge(reference, amount_cents):
        calls.append((reference, amount_cents))
        return legacypay.translate({"RESULT": fake_charge.code, "TXNID": "LPTEST"})

    fake_charge.code = legacypay.APPROVED
    fake_charge.calls = calls
    monkeypatch.setattr(legacypay, "charge", fake_charge)
    return fake_charge
