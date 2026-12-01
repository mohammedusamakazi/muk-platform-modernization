"""The anti-corruption layer translates the catalog's integer cents into the
monolith's legacy decimal dollars, and turns outages into CatalogUnavailable."""

from decimal import Decimal

import httpx
import pytest

from app.catalog_acl import CatalogClient, CatalogUnavailable

PRODUCT = {
    "sku": "NW-1002",
    "name": "Ceramic Pour-Over Set",
    "description": "Dripper, carafe and two cups.",
    "price_cents": 4850,
    "currency": "USD",
}


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/products/NW-1002":
        return httpx.Response(200, json=PRODUCT)
    if request.url.path == "/api/products":
        return httpx.Response(200, json=[PRODUCT])
    if request.url.path == "/api/products/BROKEN":
        return httpx.Response(500)
    return httpx.Response(404, json={"detail": "unknown sku"})


@pytest.fixture
def client():
    return CatalogClient(httpx.Client(transport=httpx.MockTransport(handler), base_url="http://c"))


def test_cents_become_legacy_decimal_dollars(client):
    assert client.get_product("NW-1002").price == Decimal("48.50")


def test_unknown_skus_are_left_out(client):
    assert set(client.get_products(["NW-1002", "NW-0000"])) == {"NW-1002"}


def test_server_errors_raise_catalog_unavailable(client):
    with pytest.raises(CatalogUnavailable):
        client.get_product("BROKEN")


def test_transport_errors_raise_catalog_unavailable():
    def refuse(_request):
        raise httpx.ConnectError("connection refused")

    broken = CatalogClient(httpx.Client(transport=httpx.MockTransport(refuse), base_url="http://c"))
    with pytest.raises(CatalogUnavailable):
        broken.list_products()
