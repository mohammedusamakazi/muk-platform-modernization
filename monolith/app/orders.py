"""Orders module: checkout.

Phase 0 checkout is one long database transaction that touches every module:
it locks stock rows, then calls the external payment gateway *while holding
those locks*, then writes the payment and the order. A slow gateway therefore
slows down every checkout that wants the same SKUs.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, legacypay_client
from .db import get_session
from .models import Order, OrderLine, Payment, Product, Stock
from .money import CURRENCY, to_cents
from .observability import ORDERS
from .schemas import PlaceOrderIn, merged_quantities

router = APIRouter(prefix="/api/orders", tags=["orders"])


def order_view(order: Order) -> dict:
    return {
        "order_id": order.id,
        "customer_id": order.customer_id,
        "status": order.status,
        "reason": order.cancel_reason,
        "total_cents": to_cents(order.total),
        "currency": CURRENCY,
        "items": [
            {
                "sku": line.sku,
                "quantity": line.quantity,
                "unit_price_cents": to_cents(line.unit_price),
            }
            for line in order.lines
        ],
    }


def _cancel(order: Order, reason: str) -> None:
    order.status = "CANCELLED"
    order.cancel_reason = reason


def place_order(session: Session, body: PlaceOrderIn) -> Order:
    wanted = merged_quantities(body.items)
    products = {
        p.sku: p for p in session.scalars(select(Product).where(Product.sku.in_(list(wanted))))
    }
    unknown = sorted(set(wanted) - set(products))
    if unknown:
        raise HTTPException(status_code=422, detail=f"unknown sku {', '.join(unknown)}")

    order = Order(
        id=str(uuid.uuid4()),
        customer_id=body.customer_id,
        status="PENDING",
        total=sum(products[sku].price * qty for sku, qty in wanted.items()),
        lines=[
            OrderLine(sku=sku, quantity=qty, unit_price=products[sku].price)
            for sku, qty in wanted.items()
        ],
    )
    session.add(order)
    trace.get_current_span().set_attribute("order.id", order.id)

    stock = {
        s.sku: s
        for s in session.scalars(
            select(Stock).where(Stock.sku.in_(list(wanted))).order_by(Stock.sku).with_for_update()
        )
    }
    if any(stock[sku].quantity < qty for sku, qty in wanted.items()):
        _cancel(order, "out_of_stock")
        session.commit()
        return order

    for sku, qty in wanted.items():
        stock[sku].quantity -= qty
    session.flush()

    # The external call happens inside the transaction, with stock rows locked.
    result = legacypay_client.charge(order.id, order.total)
    approved = result.get("RESULT") == legacypay_client.APPROVED
    session.add(
        Payment(
            id=str(uuid.uuid4()),
            order_id=order.id,
            amount=order.total,
            status="CAPTURED" if approved else "DECLINED",
            legacy_result_code=result.get("RESULT", "??"),
            legacy_txn_id=result.get("TXNID"),
        )
    )
    if approved:
        order.status = "CONFIRMED"
    else:
        for sku, qty in wanted.items():
            stock[sku].quantity += qty
        _cancel(order, "payment_declined")
    session.commit()
    return order


@router.post("", status_code=202)
def create_order(body: PlaceOrderIn, session: Session = Depends(get_session)) -> dict:
    order = place_order(session, body)
    ORDERS.labels(config.SERVICE_NAME, order.status).inc()
    return {"order_id": order.id, "status": order.status}


@router.get("/{order_id}")
def get_order(order_id: str, session: Session = Depends(get_session)) -> dict:
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"unknown order {order_id}")
    return order_view(order)
