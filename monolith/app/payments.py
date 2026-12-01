"""Payments module: payment status per order."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_session
from .models import Payment
from .money import CURRENCY, to_cents

router = APIRouter(prefix="/api/payments", tags=["payments"])


@router.get("/{order_id}")
def get_payment(order_id: str, session: Session = Depends(get_session)) -> dict:
    payment = session.scalar(select(Payment).where(Payment.order_id == order_id))
    if payment is None:
        raise HTTPException(status_code=404, detail=f"no payment for order {order_id}")
    return {
        "order_id": payment.order_id,
        "status": payment.status,
        "amount_cents": to_cents(payment.amount),
        "currency": CURRENCY,
    }
