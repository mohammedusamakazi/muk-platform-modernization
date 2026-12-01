"""Orders module: checkout.

Phase 2: inventory has left the monolith, so checkout can no longer be one
shared transaction. Placing an order now only writes the order and an
``OrderPlaced`` event (transactional outbox) and returns ``PENDING``. The rest
of the saga happens in ``order_saga`` as inventory answers.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from opentelemetry import trace
from sqlalchemy.orm import Session

from . import catalog_acl, config
from .db import get_session
from .messaging.events import ORDERS_TOPIC
from .messaging.outbox import add_event
from .models import Order, OrderLine
from .money import CURRENCY, to_cents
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


def place_order(session: Session, body: PlaceOrderIn) -> Order:
    wanted = merged_quantities(body.items)
    products = catalog_acl.get_products(list(wanted))  # prices come from the catalog service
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
    add_event(
        session,
        ORDERS_TOPIC,
        order.id,
        "OrderPlaced",
        {
            "order_id": order.id,
            "customer_id": order.customer_id,
            "currency": CURRENCY,
            "total_cents": to_cents(order.total),
            "items": [
                {
                    "sku": line.sku,
                    "quantity": line.quantity,
                    "unit_price_cents": to_cents(line.unit_price),
                }
                for line in order.lines
            ],
        },
        producer=config.SERVICE_NAME,
    )
    session.commit()  # the order and its event, atomically
    return order


@router.post("", status_code=202)
def create_order(body: PlaceOrderIn, session: Session = Depends(get_session)) -> dict:
    order = place_order(session, body)
    return {"order_id": order.id, "status": order.status}


@router.get("/{order_id}")
def get_order(order_id: str, session: Session = Depends(get_session)) -> dict:
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"unknown order {order_id}")
    return order_view(order)
