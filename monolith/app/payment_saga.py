"""The monolith's remaining job (phase 3): take payments for the saga.

    OrderPlaced   (orders.events)    -> remember the amount (payment PENDING)
    StockReserved (inventory.events) -> charge LegacyPay -> PaymentCaptured | PaymentDeclined
    StockRejected (inventory.events) -> payment VOIDED, nothing is charged

The two topics are consumed independently, so StockReserved can arrive before
OrderPlaced; the handler then asks to be retried (``RetryLater``).
"""

import uuid

from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, legacypay_client, payment_events
from .messaging.consumer import RetryLater
from .messaging.events import PAYMENTS_TOPIC
from .messaging.outbox import add_event
from .models import Payment
from .money import from_cents


def _payment(session: Session, order_id: str) -> Payment | None:
    trace.get_current_span().set_attribute("order.id", order_id)
    return session.scalar(
        select(Payment).where(Payment.order_id == order_id).with_for_update()
    )


def on_order_placed(session: Session, event: dict) -> None:
    data = event["data"]
    if _payment(session, data["order_id"]) is None:
        session.add(
            Payment(
                id=str(uuid.uuid4()),
                order_id=data["order_id"],
                amount=from_cents(data["total_cents"]),
                status="PENDING",
            )
        )


def on_stock_reserved(session: Session, event: dict) -> None:
    order_id = event["data"]["order_id"]
    payment = _payment(session, order_id)
    if payment is None:
        raise RetryLater(f"OrderPlaced for {order_id} not seen yet")
    if payment.status != "PENDING":
        return  # already charged: never charge twice

    result = legacypay_client.charge(order_id, payment.amount)
    payment.legacy_result_code = result.get("RESULT", "??")
    payment.legacy_txn_id = result.get("TXNID")
    outcome = payment_events.translate(result)
    payment.status = "CAPTURED" if outcome.approved else "DECLINED"
    event_type, data = payment_events.event_for(outcome, payment)
    add_event(session, PAYMENTS_TOPIC, order_id, event_type, data, producer=config.SERVICE_NAME)


def on_stock_rejected(session: Session, event: dict) -> None:
    payment = _payment(session, event["data"]["order_id"])
    if payment is not None and payment.status == "PENDING":
        payment.status = "VOIDED"


ORDERS_HANDLERS = {"OrderPlaced": on_order_placed}
INVENTORY_HANDLERS = {"StockReserved": on_stock_reserved, "StockRejected": on_stock_rejected}
