"""Phase 3 behaviour: the monolith only takes payments. Events are fed straight
into the handlers; the outbox shows what would be published."""

import uuid

import pytest
from sqlalchemy import select

from app import db, payment_events, payment_saga
from app.messaging.consumer import RetryLater, handle_event
from app.messaging.events import envelope
from app.messaging.outbox import OutboxMessage
from tests.contracts import assert_matches_contract, example


def deliver(handlers, event_type, **data):
    return handle_event(envelope(event_type, data, producer="test"), handlers, "test")


def order_placed(order_id, total_cents):
    deliver(payment_saga.ORDERS_HANDLERS, "OrderPlaced", order_id=order_id, customer_id="c",
            currency="USD", total_cents=total_cents,
            items=[{"sku": "NW-1001", "quantity": 1, "unit_price_cents": total_cents}])


def outbox(event_type):
    with db.SessionLocal() as session:
        rows = session.scalars(select(OutboxMessage).where(OutboxMessage.event_type == event_type))
        return [row.payload for row in rows]


def payment(client, order_id):
    return client.get(f"/api/payments/{order_id}").json()


def test_orders_have_left_the_monolith(client):
    assert client.get(f"/api/orders/{uuid.uuid4()}").status_code == 404


def test_stock_reserved_charges_and_publishes_payment_captured(client, gateway):
    order_id = str(uuid.uuid4())
    order_placed(order_id, 3400)
    assert payment(client, order_id)["status"] == "PENDING"

    deliver(payment_saga.INVENTORY_HANDLERS, "StockReserved", order_id=order_id)

    assert payment(client, order_id)["status"] == "CAPTURED"
    [event] = outbox("PaymentCaptured")
    assert_matches_contract(event, "payment-captured")
    assert event["data"]["amount_cents"] == 3400


def test_declines_are_published_without_legacy_codes(client, gateway):
    gateway.result["code"] = "51"
    order_id = str(uuid.uuid4())
    order_placed(order_id, 74700)
    deliver(payment_saga.INVENTORY_HANDLERS, "StockReserved", order_id=order_id)

    assert payment(client, order_id)["status"] == "DECLINED"
    [event] = outbox("PaymentDeclined")
    assert_matches_contract(event, "payment-declined")
    assert event["data"]["decline_reason"] == "insufficient_funds"
    assert "51" not in str(event)


def test_stock_reserved_before_order_placed_is_retried(client, gateway):
    event = envelope("StockReserved", {"order_id": str(uuid.uuid4())}, producer="test")
    with pytest.raises(RetryLater):
        handle_event(event, payment_saga.INVENTORY_HANDLERS, "test")


def test_stock_rejected_voids_without_charging(client, gateway):
    order_id = str(uuid.uuid4())
    order_placed(order_id, 5500)
    deliver(payment_saga.INVENTORY_HANDLERS, "StockRejected", order_id=order_id,
            reason="out_of_stock", sku="NW-1012")
    assert payment(client, order_id)["status"] == "VOIDED"
    assert gateway.calls == []


def test_a_payment_is_never_taken_twice(client, gateway):
    order_id = str(uuid.uuid4())
    order_placed(order_id, 3400)
    deliver(payment_saga.INVENTORY_HANDLERS, "StockReserved", order_id=order_id)
    deliver(payment_saga.INVENTORY_HANDLERS, "StockReserved", order_id=order_id)  # new event_id
    assert len(gateway.calls) == 1


def test_consumes_the_canonical_examples(client, gateway):
    placed = example("order-placed")
    placed["event_id"] = str(uuid.uuid4())
    assert handle_event(placed, payment_saga.ORDERS_HANDLERS, "test")
    reserved = example("stock-reserved")
    reserved["event_id"] = str(uuid.uuid4())
    assert handle_event(reserved, payment_saga.INVENTORY_HANDLERS, "test")


@pytest.mark.parametrize(
    ("code", "approved", "reason"),
    [("00", True, None), ("51", False, "insufficient_funds"), ("05", False, "do_not_honor"),
     ("96", False, "provider_error"), (None, False, "provider_error")],
)
def test_acl_translates_legacy_codes(code, approved, reason):
    outcome = payment_events.translate({"RESULT": code})
    assert (outcome.approved, outcome.decline_reason) == (approved, reason)
