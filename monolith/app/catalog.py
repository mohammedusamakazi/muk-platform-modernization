"""Catalog module: product listing and detail."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_session
from .money import CURRENCY, to_cents
from .models import Product

router = APIRouter(prefix="/api/products", tags=["catalog"])


def product_view(p: Product) -> dict:
    return {
        "sku": p.sku,
        "name": p.name,
        "description": p.description,
        "price_cents": to_cents(p.price),
        "currency": CURRENCY,
    }


@router.get("")
def list_products(session: Session = Depends(get_session)) -> list[dict]:
    return [product_view(p) for p in session.scalars(select(Product).order_by(Product.sku))]


@router.get("/{sku}")
def get_product(sku: str, session: Session = Depends(get_session)) -> dict:
    product = session.get(Product, sku)
    if product is None:
        raise HTTPException(status_code=404, detail=f"unknown sku {sku}")
    return product_view(product)
