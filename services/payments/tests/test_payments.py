"""The payments service in isolation: events are fed straight into the handlers
and LegacyPay is replaced at the anti-corruption layer."""

import uuid

import pytest
from sqlalchemy import select

from app import db, saga
from app.messaging.consumer import RetryLater, handle_event
from app.messaging.events import envelope
from app.messaging.outbox import OutboxMessage
from tests.contracts import assert_matches_contract, example


def deliver(handlers, event_type, **data):
    return handle_event(envelope(event_type, data, producer="test"), handlers, "test")


def order_placed(order_id, total_cents):
    deliver(saga.ORDERS_HANDLERS, "OrderPlaced", order_id=order_id, customer_id="c",
            currency="USD", total_cents=total_cents,
            items=[{"sku": "NW-1001", "quantity": 1, "unit_price_cents": total_cents}])


def outbox(event_type):
    with db.SessionLocal() as session:
        rows = session.scalars(select(OutboxMessage).where(OutboxMessage.event_type == event_type))
        return [row.payload for row in rows]


def payment(client, order_id):
    response = client.get(f"/api/payments/{order_id}")
    assert response.headers["x-served-by"] == "payments"
    return response.json()


def test_captures_after_stock_is_reserved(client, gateway):
    order_id = str(uuid.uuid4())
    order_placed(order_id, 3400)
    assert payment(client, order_id)["status"] == "PENDING"

    deliver(saga.INVENTORY_HANDLERS, "StockReserved", order_id=order_id)

    assert payment(client, order_id) == {
        "order_id": order_id, "status": "CAPTURED", "amount_cents": 3400, "currency": "USD"
    }
    [event] = outbox("PaymentCaptured")
    assert_matches_contract(event, "payment-captured")
    assert gateway.calls == [(order_id, 3400)]


def test_declines_carry_a_domain_reason(client, gateway):
    gateway.code = "51"
    order_id = str(uuid.uuid4())
    order_placed(order_id, 74700)
    deliver(saga.INVENTORY_HANDLERS, "StockReserved", order_id=order_id)

    assert payment(client, order_id)["status"] == "DECLINED"
    [event] = outbox("PaymentDeclined")
    assert_matches_contract(event, "payment-declined")
    assert event["data"]["decline_reason"] == "insufficient_funds"


def test_stock_reserved_before_order_placed_is_retried(client, gateway):
    event = envelope("StockReserved", {"order_id": str(uuid.uuid4())}, producer="test")
    with pytest.raises(RetryLater):
        handle_event(event, saga.INVENTORY_HANDLERS, "test")


def test_stock_rejected_voids_without_charging(client, gateway):
    order_id = str(uuid.uuid4())
    order_placed(order_id, 5500)
    deliver(saga.INVENTORY_HANDLERS, "StockRejected", order_id=order_id,
            reason="out_of_stock", sku="NW-1012")
    assert payment(client, order_id)["status"] == "VOIDED"
    assert gateway.calls == []


def test_never_charges_twice(client, gateway):
    order_id = str(uuid.uuid4())
    order_placed(order_id, 3400)
    deliver(saga.INVENTORY_HANDLERS, "StockReserved", order_id=order_id)
    deliver(saga.INVENTORY_HANDLERS, "StockReserved", order_id=order_id)
    assert len(gateway.calls) == 1


def test_consumes_the_canonical_examples(client, gateway):
    for name, handlers in [("order-placed", saga.ORDERS_HANDLERS),
                           ("stock-reserved", saga.INVENTORY_HANDLERS)]:
        event = example(name)
        event["event_id"] = str(uuid.uuid4())
        assert handle_event(event, handlers, "test") is True
