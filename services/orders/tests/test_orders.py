"""The orders service in isolation: Kafka and the catalog are replaced by the
outbox table and a price stub; events are fed straight into the handlers."""

import uuid
from decimal import Decimal

from sqlalchemy import select

from app import db, saga
from app.backfill import to_cents
from app.messaging.consumer import handle_event
from app.messaging.events import envelope
from app.messaging.outbox import OutboxMessage
from tests.contracts import assert_matches_contract, example


def place(client, *items):
    body = {"customer_id": "cust-1", "items": [{"sku": s, "quantity": q} for s, q in items]}
    response = client.post("/api/orders", json=body)
    assert response.status_code == 202, response.text
    assert response.headers["x-served-by"] == "orders"
    return response.json()["order_id"]


def outbox(event_type):
    with db.SessionLocal() as session:
        rows = session.scalars(select(OutboxMessage).where(OutboxMessage.event_type == event_type))
        return [row.payload for row in rows]


def deliver(handlers, event_type, **data):
    event = envelope(event_type, data, producer="test")
    return handle_event(event, handlers, "test")


def status(client, order_id):
    order = client.get(f"/api/orders/{order_id}").json()
    return order["status"], order["reason"]


def test_place_order_emits_a_valid_order_placed(client):
    order_id = place(client, ("NW-1001", 1), ("NW-1006", 2))
    assert status(client, order_id) == ("PENDING", None)
    [event] = outbox("OrderPlaced")
    assert_matches_contract(event, "order-placed")
    assert event["data"]["total_cents"] == 7900


def test_payment_captured_confirms(client):
    order_id = place(client, ("NW-1001", 1))
    deliver(saga.PAYMENTS_HANDLERS, "PaymentCaptured", order_id=order_id,
            payment_id=str(uuid.uuid4()), amount_cents=3400, currency="USD")
    assert status(client, order_id) == ("CONFIRMED", None)
    [event] = outbox("OrderConfirmed")
    assert_matches_contract(event, "order-confirmed")


def test_payment_declined_cancels_and_triggers_compensation(client):
    order_id = place(client, ("NW-1011", 3))
    deliver(saga.PAYMENTS_HANDLERS, "PaymentDeclined", order_id=order_id,
            payment_id=str(uuid.uuid4()), decline_reason="insufficient_funds")
    assert status(client, order_id) == ("CANCELLED", "payment_declined")
    [event] = outbox("OrderCancelled")
    assert_matches_contract(event, "order-cancelled")


def test_stock_rejected_cancels(client):
    order_id = place(client, ("NW-1012", 1))
    deliver(saga.INVENTORY_HANDLERS, "StockRejected", order_id=order_id,
            reason="out_of_stock", sku="NW-1012")
    assert status(client, order_id) == ("CANCELLED", "out_of_stock")


def test_late_events_do_not_reopen_a_final_order(client):
    order_id = place(client, ("NW-1001", 1))
    deliver(saga.INVENTORY_HANDLERS, "StockRejected", order_id=order_id,
            reason="out_of_stock", sku="NW-1001")
    deliver(saga.PAYMENTS_HANDLERS, "PaymentCaptured", order_id=order_id,
            payment_id=str(uuid.uuid4()), amount_cents=3400, currency="USD")
    assert status(client, order_id) == ("CANCELLED", "out_of_stock")


def test_consumes_the_canonical_examples(client):
    for name, handlers in [("stock-rejected", saga.INVENTORY_HANDLERS),
                           ("payment-captured", saga.PAYMENTS_HANDLERS),
                           ("payment-declined", saga.PAYMENTS_HANDLERS)]:
        event = example(name)
        event["event_id"] = str(uuid.uuid4())
        assert handle_event(event, handlers, "test") is True


def test_unknown_sku_is_rejected(client):
    body = {"customer_id": "cust-1", "items": [{"sku": "NW-9999", "quantity": 1}]}
    assert client.post("/api/orders", json=body).status_code == 422


def test_backfill_converts_dollars_to_cents():
    assert to_cents(Decimal("48.50")) == 4850
    assert to_cents(Decimal("249.00")) == 24900
