"""Prices come from the catalog service at the moment an order is placed.

Orders and catalog share the same money model (integer cents), so unlike the
monolith this needs no anti-corruption layer, just a small client.
"""

import httpx

from . import config


class CatalogUnavailable(RuntimeError):
    pass


class CatalogClient:
    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def prices(self, skus: list[str]) -> dict[str, int]:
        """Unit price in cents for each known SKU; unknown SKUs are absent."""
        found: dict[str, int] = {}
        for sku in skus:
            try:
                response = self._http.get(f"/api/products/{sku}")
            except httpx.TransportError as exc:
                raise CatalogUnavailable(str(exc)) from exc
            if response.status_code == 404:
                continue
            if response.status_code != 200:
                raise CatalogUnavailable(f"catalog answered {response.status_code}")
            found[sku] = int(response.json()["price_cents"])
        return found


_default = CatalogClient(httpx.Client(base_url=config.CATALOG_URL, timeout=2.0))
prices = _default.prices
