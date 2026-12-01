"""End-to-end smoke tests, run through the gateway exactly as a client would.

The same tests run unchanged in every migration phase: the public API never
changes. Only ``expected.json`` (which backend serves each route and which
services appear in a checkout trace) changes from phase to phase.
"""

import json
import os
import time
import urllib.parse
from pathlib import Path

import httpx
import pytest

BASE_URL = os.getenv("BASE_URL", "http://localhost:8080")
JAEGER_URL = os.getenv("JAEGER_URL", "http://localhost:16686")
EXPECTED = json.loads(Path(__file__).with_name("expected.json").read_text())
FINAL = {"CONFIRMED", "CANCELLED"}


@pytest.fixture(scope="module")
def api():
    with httpx.Client(base_url=BASE_URL, timeout=10) as client:
        yield client


def served_by(response: httpx.Response, route: str) -> None:
    allowed = EXPECTED["routing"][route]
    assert response.headers.get("x-served-by") in allowed, (
        f"{route} served by {response.headers.get('x-served-by')!r}, expected one of {allowed}"
    )


def eventually(fn, timeout=60.0, interval=0.5):
    """Poll ``fn`` until it returns a truthy value (checkout is asynchronous from phase 2)."""
    deadline = time.monotonic() + timeout
    while True:
        value = fn()
        if value or time.monotonic() > deadline:
            return value
        time.sleep(interval)


def available(api, sku: str) -> int:
    response = api.get(f"/api/stock/{sku}")
    response.raise_for_status()
    served_by(response, "stock")
    return response.json()["available"]


def place_order(api, *items):
    body = {"customer_id": "smoke-test", "items": [{"sku": s, "quantity": q} for s, q in items]}
    response = api.post("/api/orders", json=body)
    assert response.status_code == 202, response.text
    served_by(response, "orders")
    order_id = response.json()["order_id"]

    def final_state():
        order = api.get(f"/api/orders/{order_id}").json()
        return order if order["status"] in FINAL else None

    order = eventually(final_state)
    assert order, f"order {order_id} never reached a final state"
    return order


def test_catalog_is_served_by_the_expected_backend(api):
    seen = set()
    for _ in range(20):
        response = api.get("/api/products")
        response.raise_for_status()
        served_by(response, "products")
        seen.add(response.headers["x-served-by"])
    products = {p["sku"]: p for p in response.json()}
    assert products["NW-1001"]["price_cents"] == 3400
    assert products["NW-1001"]["currency"] == "USD"
    print(f"/api/products served by {sorted(seen)}")


def test_product_detail_and_404(api):
    assert api.get("/api/products/NW-1002").json()["price_cents"] == 4850
    assert api.get("/api/products/NW-0000").status_code == 404


def test_happy_checkout_confirms_order_and_takes_stock(api):
    before = available(api, "NW-1001")
    order = place_order(api, ("NW-1001", 1), ("NW-1006", 2))

    assert order["status"] == "CONFIRMED", order
    assert order["total_cents"] == 3400 + 2 * 2250

    payment = api.get(f"/api/payments/{order['order_id']}")
    served_by(payment, "payments")
    assert payment.json()["status"] == "CAPTURED"
    assert payment.json()["amount_cents"] == order["total_cents"]
    assert eventually(lambda: available(api, "NW-1001") == before - 1, timeout=20)


def test_out_of_stock_cancels_the_order(api):
    order = place_order(api, ("NW-1012", 1))
    assert (order["status"], order["reason"]) == ("CANCELLED", "out_of_stock")


def test_declined_payment_cancels_and_releases_stock(api):
    before = available(api, "NW-1011")
    order = place_order(api, ("NW-1011", 3))  # 747.00 is above LegacyPay's limit

    assert (order["status"], order["reason"]) == ("CANCELLED", "payment_declined")
    assert eventually(lambda: available(api, "NW-1011") == before, timeout=30), (
        "reserved stock was not released after the payment was declined"
    )


def test_unknown_sku_is_rejected(api):
    body = {"customer_id": "smoke-test", "items": [{"sku": "NW-0000", "quantity": 1}]}
    response = api.post("/api/orders", json=body)
    assert response.status_code == 422


def test_checkout_trace_spans_the_expected_services(api):
    order = place_order(api, ("NW-1003", 1))
    assert order["status"] == "CONFIRMED"
    expected = set(EXPECTED["trace_services"])
    query = urllib.parse.urlencode(
        {
            "service": EXPECTED["entry_service"],
            "tags": json.dumps({"order.id": order["order_id"]}),
            "lookback": "1h",
            "limit": 5,
        }
    )

    def services_in_trace():
        response = httpx.get(f"{JAEGER_URL}/api/traces?{query}", timeout=10)
        if response.status_code != 200:
            return None
        found = set()
        for trace in response.json().get("data") or []:
            found |= {p["serviceName"] for p in trace["processes"].values()}
        return found if expected <= found else None

    found = eventually(services_in_trace, timeout=90, interval=3)
    assert found, f"no trace for order {order['order_id']} covering {sorted(expected)}"
    print(f"checkout trace covers {sorted(found)}")
