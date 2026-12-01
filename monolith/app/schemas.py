"""Public request bodies. The public API stays identical in every migration phase."""

from pydantic import BaseModel, Field


class OrderItemIn(BaseModel):
    sku: str = Field(min_length=1, max_length=32)
    quantity: int = Field(ge=1, le=20)


class PlaceOrderIn(BaseModel):
    customer_id: str = Field(min_length=1, max_length=64)
    items: list[OrderItemIn] = Field(min_length=1, max_length=20)


def merged_quantities(items: list[OrderItemIn]) -> dict[str, int]:
    """Collapse duplicate SKUs into one line each, sorted for deterministic locking."""
    totals: dict[str, int] = {}
    for item in items:
        totals[item.sku] = totals.get(item.sku, 0) + item.quantity
    return dict(sorted(totals.items()))
