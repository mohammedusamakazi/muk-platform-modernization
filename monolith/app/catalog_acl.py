"""Anti-corruption layer between the monolith and the new catalog service.

From phase 1 the catalog service owns product data. The rest of the monolith
still thinks in its legacy model (``Decimal`` dollars, a ``Product``-like
object), so this module is the only place that knows the catalog's HTTP API
and its integer-cents money model. When the catalog changes, only this file
changes.
"""

from dataclasses import dataclass
from decimal import Decimal

import httpx

from . import config
from .money import from_cents


class CatalogUnavailable(RuntimeError):
    """The catalog service could not be reached; callers turn this into a 503."""


@dataclass(frozen=True)
class CatalogProduct:
    """The monolith's view of a product: legacy-style decimal price."""

    sku: str
    name: str
    description: str
    price: Decimal


def _translate(payload: dict) -> CatalogProduct:
    return CatalogProduct(
        sku=payload["sku"],
        name=payload["name"],
        description=payload.get("description", ""),
        price=from_cents(int(payload["price_cents"])),
    )


class CatalogClient:
    """HTTP client for the catalog service. Retries transport errors, never 4xx."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def _get(self, path: str) -> httpx.Response:
        last_error: Exception | None = None
        for _ in range(3):
            try:
                return self._http.get(path)
            except httpx.TransportError as exc:
                last_error = exc
        raise CatalogUnavailable(str(last_error))

    def list_products(self) -> list[CatalogProduct]:
        response = self._get("/api/products")
        if response.status_code != 200:
            raise CatalogUnavailable(f"catalog answered {response.status_code}")
        return [_translate(p) for p in response.json()]

    def get_product(self, sku: str) -> CatalogProduct | None:
        response = self._get(f"/api/products/{sku}")
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise CatalogUnavailable(f"catalog answered {response.status_code}")
        return _translate(response.json())

    def get_products(self, skus: list[str]) -> dict[str, CatalogProduct]:
        """Look up several SKUs; unknown SKUs are simply absent from the result."""
        found = (self.get_product(sku) for sku in skus)
        return {p.sku: p for p in found if p is not None}


_default = CatalogClient(httpx.Client(base_url=config.CATALOG_URL, timeout=2.0))

# Module-level entry points used by the rest of the monolith (and patched in tests).
list_products = _default.list_products
get_product = _default.get_product
get_products = _default.get_products
