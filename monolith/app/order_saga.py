"""The monolith's side of the checkout saga (phase 2).

    OrderPlaced --> inventory --> StockReserved --> [monolith: charge LegacyPay]
                                                        |-> OrderConfirmed
                                                        `-> OrderCancelled(payment_declined)
                              `-> StockRejected --> OrderCancelled(out_of_stock)

Payments is still a module of the monolith, so it is called directly here.
``OrderCancelled`` is the compensation signal: inventory releases the stock.
"""

import uuid

from opentelemetry import trace
from sqlalchemy.orm import Session

from . import config, legacypay_client
from .messaging.events import ORDERS_TOPIC
from .messaging.outbox import add_event
from .models import Order, Payment
from .observability import ORDERS


def _pending_order(session: Session, event: dict) -> Order | None:
    order_id = event["data"]["order_id"]
    trace.get_current_span().set_attribute("order.id", order_id)
    order = session.get(Order, order_id, with_for_update=True)
    return order if order is not None and order.status == "PENDING" else None


def _finish(session: Session, order: Order, status: str, reason: str | None = None) -> None:
    order.status = status
    order.cancel_reason = reason
    if status == "CONFIRMED":
        add_event(session, ORDERS_TOPIC, order.id, "OrderConfirmed", {"order_id": order.id},
                  producer=config.SERVICE_NAME)
    else:
        add_event(session, ORDERS_TOPIC, order.id, "OrderCancelled",
                  {"order_id": order.id, "reason": reason}, producer=config.SERVICE_NAME)
    ORDERS.labels(config.SERVICE_NAME, status).inc()


def on_stock_reserved(session: Session, event: dict) -> None:
    order = _pending_order(session, event)
    if order is None:
        return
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
        _finish(session, order, "CONFIRMED")
    else:
        _finish(session, order, "CANCELLED", "payment_declined")


def on_stock_rejected(session: Session, event: dict) -> None:
    order = _pending_order(session, event)
    if order is not None:
        _finish(session, order, "CANCELLED", "out_of_stock")


HANDLERS = {"StockReserved": on_stock_reserved, "StockRejected": on_stock_rejected}
