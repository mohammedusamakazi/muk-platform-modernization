"""Public orders API: identical request and response shapes to the monolith's."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from opentelemetry import trace
from sqlalchemy.orm import Session

from . import catalog_client, config
from .db import get_session
from .messaging.events import ORDERS_TOPIC
from .messaging.outbox import add_event
from .models import Order, OrderLine
from .schemas import PlaceOrderIn, merged_quantities

router = APIRouter(prefix="/api/orders", tags=["orders"])


def line_view(line: OrderLine) -> dict:
    return {"sku": line.sku, "quantity": line.quantity, "unit_price_cents": line.unit_price_cents}


def order_view(order: Order) -> dict:
    return {
        "order_id": order.id,
        "customer_id": order.customer_id,
        "status": order.status,
        "reason": order.cancel_reason,
        "total_cents": order.total_cents,
        "currency": order.currency,
        "items": [line_view(line) for line in order.lines],
    }


def place_order(session: Session, body: PlaceOrderIn) -> Order:
    wanted = merged_quantities(body.items)
    prices = catalog_client.prices(list(wanted))
    unknown = sorted(set(wanted) - set(prices))
    if unknown:
        raise HTTPException(status_code=422, detail=f"unknown sku {', '.join(unknown)}")

    lines = [OrderLine(sku=s, quantity=q, unit_price_cents=prices[s]) for s, q in wanted.items()]
    order = Order(
        id=str(uuid.uuid4()),
        customer_id=body.customer_id,
        status="PENDING",
        total_cents=sum(line.quantity * line.unit_price_cents for line in lines),
        currency="USD",
        lines=lines,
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
            "currency": order.currency,
            "total_cents": order.total_cents,
            "items": [line_view(line) for line in lines],
        },
        producer=config.SERVICE_NAME,
    )
    session.commit()  # the order and its OrderPlaced event, atomically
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
