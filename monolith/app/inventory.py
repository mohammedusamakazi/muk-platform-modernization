"""Inventory module: stock levels."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .db import get_session
from .models import Stock

router = APIRouter(prefix="/api/stock", tags=["inventory"])


@router.get("/{sku}")
def get_stock(sku: str, session: Session = Depends(get_session)) -> dict:
    stock = session.get(Stock, sku)
    if stock is None:
        raise HTTPException(status_code=404, detail=f"unknown sku {sku}")
    return {"sku": stock.sku, "available": stock.quantity}
