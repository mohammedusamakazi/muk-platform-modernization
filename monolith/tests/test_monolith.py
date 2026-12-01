"""Phase 2 behaviour: the monolith owns orders and payments and talks to the
inventory service through events. Kafka is not needed: tests read the outbox
and feed events straight into the consumer's handler."""

import uuid

from app import db, order_saga
from app.messaging.consumer import handle_event
from app.messaging.events import envelope
from app.messaging.outbox import OutboxMessage
from sqlalchemy import select

from tests.contracts import assert_matches_contract, example


def place(client, *items):
    body = {"customer_id": "cust-1", "items": [{"sku": s, "quantity": q} for s, q in items]}
    response = client.post("/api/orders", json=body)
    assert response.status_code == 202, response.text
    return response.json()


def outbox(event_type):
    with db.SessionLocal() as session:
        rows = session.scalars(
            select(OutboxMessage).where(OutboxMessage.event_type == event_type)
        ).all()
        return [row.payload for row in rows]


def inventory_says(event_type, order_id, **extra):
    event = envelope(event_type, {"order_id": order_id, **extra}, producer="inventory")
    return handle_event(event, order_saga.HANDLERS, "test")


def test_products_come_from_the_catalog(client):
    response = client.get("/api/products/NW-1002")
    assert response.json()["price_cents"] == 4850
    assert response.headers["x-served-by"] == "monolith"


def test_stock_endpoint_has_left_the_monolith(client):
    assert client.get("/api/stock/NW-1001").status_code == 404


def test_placing_an_order_emits_a_valid_order_placed_event(client):
    placed = place(client, ("NW-1001", 1), ("NW-1006", 2))
    assert placed["status"] == "PENDING"

    [event] = outbox("OrderPlaced")
    assert_matches_contract(event, "order-placed")
    assert event["data"]["order_id"] == placed["order_id"]
    assert event["data"]["total_cents"] == 3400 + 2 * 2250


def test_stock_reserved_and_payment_approved_confirms(client, gateway):
    order_id = place(client, ("NW-1001", 1))["order_id"]
    assert inventory_says("StockReserved", order_id)

    assert client.get(f"/api/orders/{order_id}").json()["status"] == "CONFIRMED"
    assert client.get(f"/api/payments/{order_id}").json()["status"] == "CAPTURED"
    [event] = outbox("OrderConfirmed")
    assert_matches_contract(event, "order-confirmed")


def test_declined_payment_cancels_and_compensates(client, gateway):
    gateway.result["code"] = "51"
    order_id = place(client, ("NW-1011", 3))["order_id"]
    inventory_says("StockReserved", order_id)

    order = client.get(f"/api/orders/{order_id}").json()
    assert (order["status"], order["reason"]) == ("CANCELLED", "payment_declined")
    [event] = outbox("OrderCancelled")  # inventory releases the reservation on this
    assert_matches_contract(event, "order-cancelled")


def test_stock_rejected_cancels_without_charging(client, gateway):
    order_id = place(client, ("NW-1012", 1))["order_id"]
    inventory_says("StockRejected", order_id, reason="out_of_stock", sku="NW-1012")

    order = client.get(f"/api/orders/{order_id}").json()
    assert (order["status"], order["reason"]) == ("CANCELLED", "out_of_stock")
    assert gateway.calls == []


def test_redelivered_events_are_processed_once(client, gateway):
    order_id = place(client, ("NW-1001", 1))["order_id"]
    event = envelope("StockReserved", {"order_id": order_id}, producer="inventory")

    assert handle_event(event, order_saga.HANDLERS, "test") is True
    assert handle_event(event, order_saga.HANDLERS, "test") is False
    assert len(gateway.calls) == 1


def test_consumer_accepts_the_canonical_inventory_examples(client, gateway):
    for name in ("stock-reserved", "stock-rejected"):
        event = example(name)
        event["event_id"] = str(uuid.uuid4())
        assert handle_event(event, order_saga.HANDLERS, "test") is True  # unknown order: no-op


def test_unknown_sku_is_rejected(client):
    body = {"customer_id": "cust-1", "items": [{"sku": "NW-9999", "quantity": 1}]}
    assert client.post("/api/orders", json=body).status_code == 422
