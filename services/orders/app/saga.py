"""The orders service's side of the checkout saga.

    StockRejected   -> CANCELLED(out_of_stock)     + OrderCancelled
    PaymentCaptured -> CONFIRMED                   + OrderConfirmed
    PaymentDeclined -> CANCELLED(payment_declined) + OrderCancelled  (inventory compensates)

Only PENDING orders change state, so late or repeated events are harmless.
"""

from opentelemetry import trace
from sqlalchemy.orm import Session

from . import config
from .messaging.events import ORDERS_TOPIC
from .messaging.outbox import add_event
from .models import Order
from .observability import ORDERS


def _pending_order(session: Session, event: dict) -> Order | None:
    order_id = event["data"]["order_id"]
    trace.get_current_span().set_attribute("order.id", order_id)
    order = session.get(Order, order_id, with_for_update=True)
    return order if order is not None and order.status == "PENDING" else None


def _confirm(session: Session, order: Order) -> None:
    order.status = "CONFIRMED"
    add_event(session, ORDERS_TOPIC, order.id, "OrderConfirmed", {"order_id": order.id},
              producer=config.SERVICE_NAME)
    ORDERS.labels(config.SERVICE_NAME, order.status).inc()


def _cancel(session: Session, order: Order, reason: str) -> None:
    order.status = "CANCELLED"
    order.cancel_reason = reason
    add_event(session, ORDERS_TOPIC, order.id, "OrderCancelled",
              {"order_id": order.id, "reason": reason}, producer=config.SERVICE_NAME)
    ORDERS.labels(config.SERVICE_NAME, order.status).inc()


def on_stock_rejected(session: Session, event: dict) -> None:
    if order := _pending_order(session, event):
        _cancel(session, order, "out_of_stock")


def on_payment_captured(session: Session, event: dict) -> None:
    if order := _pending_order(session, event):
        _confirm(session, order)


def on_payment_declined(session: Session, event: dict) -> None:
    if order := _pending_order(session, event):
        _cancel(session, order, "payment_declined")


INVENTORY_HANDLERS = {"StockRejected": on_stock_rejected}
PAYMENTS_HANDLERS = {
    "PaymentCaptured": on_payment_captured,
    "PaymentDeclined": on_payment_declined,
}
