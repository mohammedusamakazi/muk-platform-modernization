"""Catalog endpoints, now backed by the catalog service through the anti-corruption layer.

While the gateway shifts /api/products from the monolith to the catalog service
(10% -> 50% -> 100%), both backends return the same data from the same owner.
"""

from fastapi import APIRouter, HTTPException

from . import catalog_acl
from .money import CURRENCY, to_cents

router = APIRouter(prefix="/api/products", tags=["catalog"])


def product_view(p: catalog_acl.CatalogProduct) -> dict:
    return {
        "sku": p.sku,
        "name": p.name,
        "description": p.description,
        "price_cents": to_cents(p.price),
        "currency": CURRENCY,
    }


@router.get("")
def list_products() -> list[dict]:
    return [product_view(p) for p in catalog_acl.list_products()]


@router.get("/{sku}")
def get_product(sku: str) -> dict:
    product = catalog_acl.get_product(sku)
    if product is None:
        raise HTTPException(status_code=404, detail=f"unknown sku {sku}")
    return product_view(product)
