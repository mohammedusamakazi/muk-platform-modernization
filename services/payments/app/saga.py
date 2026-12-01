"""The payments service's side of the checkout saga (moved here from the monolith).

    OrderPlaced   (orders.events)    -> remember the amount (payment PENDING)
    StockReserved (inventory.events) -> charge -> PaymentCaptured | PaymentDeclined
    StockRejected (inventory.events) -> payment VOIDED, nothing is charged

The two topics are consumed independently, so StockReserved can arrive before
OrderPlaced; the handler then asks to be retried (``RetryLater``).
"""

import uuid

from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .acl import legacypay
from .messaging.consumer import RetryLater
from .messaging.events import PAYMENTS_TOPIC
from .messaging.outbox import add_event
from .models import Payment


def _payment(session: Session, order_id: str) -> Payment | None:
    trace.get_current_span().set_attribute("order.id", order_id)
    return session.scalar(select(Payment).where(Payment.order_id == order_id).with_for_update())


def on_order_placed(session: Session, event: dict) -> None:
    data = event["data"]
    if _payment(session, data["order_id"]) is None:
        session.add(
            Payment(
                id=str(uuid.uuid4()),
                order_id=data["order_id"],
                amount_cents=data["total_cents"],
                currency=data["currency"],
                status="PENDING",
            )
        )


def on_stock_reserved(session: Session, event: dict) -> None:
    order_id = event["data"]["order_id"]
    payment = _payment(session, order_id)
    if payment is None:
        raise RetryLater(f"OrderPlaced for {order_id} not seen yet")
    if payment.status != "PENDING":
        return  # already settled: never charge twice

    outcome = legacypay.charge(order_id, payment.amount_cents)
    payment.provider_ref = outcome.provider_ref
    if outcome.approved:
        payment.status = "CAPTURED"
        event_type, data = "PaymentCaptured", {
            "order_id": order_id,
            "payment_id": payment.id,
            "amount_cents": payment.amount_cents,
            "currency": payment.currency,
        }
    else:
        payment.status = "DECLINED"
        payment.decline_reason = outcome.decline_reason
        event_type, data = "PaymentDeclined", {
            "order_id": order_id,
            "payment_id": payment.id,
            "decline_reason": outcome.decline_reason,
        }
    add_event(session, PAYMENTS_TOPIC, order_id, event_type, data, producer=config.SERVICE_NAME)


def on_stock_rejected(session: Session, event: dict) -> None:
    payment = _payment(session, event["data"]["order_id"])
    if payment is not None and payment.status == "PENDING":
        payment.status = "VOIDED"


ORDERS_HANDLERS = {"OrderPlaced": on_order_placed}
INVENTORY_HANDLERS = {"StockReserved": on_stock_reserved, "StockRejected": on_stock_rejected}
