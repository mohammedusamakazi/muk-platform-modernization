"""Event envelope and topic names. Schemas live in /contracts/events."""

import uuid
from datetime import UTC, datetime

ORDERS_TOPIC = "orders.events"
INVENTORY_TOPIC = "inventory.events"
PAYMENTS_TOPIC = "payments.events"


def envelope(event_type: str, data: dict, producer: str) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "event_version": 1,
        "occurred_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "producer": producer,
        "data": data,
    }
