import os

import pytest

if not os.getenv("DATABASE_URL"):
    pytest.skip(
        "DATABASE_URL is not set; CI provides a PostgreSQL service container",
        allow_module_level=True,
    )

from fastapi.testclient import TestClient  # noqa: E402

from decimal import Decimal  # noqa: E402

from app import catalog_acl, db, legacypay_client, seed  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def fresh_database(client):
    db.Base.metadata.drop_all(db.engine())
    db.Base.metadata.create_all(db.engine())
    with db.SessionLocal() as session:
        seed.seed_if_empty(session)


@pytest.fixture
def gateway(monkeypatch):
    """Replace LegacyPay with a stub that approves everything unless told otherwise."""
    calls = []
    result = {"code": legacypay_client.APPROVED}

    def fake_charge(reference, amount):
        calls.append((reference, amount))
        return {"RESULT": result["code"], "TXNID": "LPTEST"}

    monkeypatch.setattr(legacypay_client, "charge", fake_charge)
    fake_charge.calls = calls
    fake_charge.result = result
    return fake_charge


@pytest.fixture(autouse=True)
def catalog(monkeypatch):
    """Stand-in for the catalog service, built from the same seed data."""
    products = {
        sku: catalog_acl.CatalogProduct(sku, name, description, Decimal(price))
        for sku, name, description, price, _stock in seed.CATALOG
    }
    monkeypatch.setattr(catalog_acl, "list_products", lambda: list(products.values()))
    monkeypatch.setattr(catalog_acl, "get_product", products.get)
    monkeypatch.setattr(
        catalog_acl, "get_products", lambda skus: {s: products[s] for s in skus if s in products}
    )
    return products
