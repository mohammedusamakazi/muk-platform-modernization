def place(client, *items, customer="cust-1"):
    body = {"customer_id": customer, "items": [{"sku": s, "quantity": q} for s, q in items]}
    return client.post("/api/orders", json=body)


def available(client, sku):
    return client.get(f"/api/stock/{sku}").json()["available"]


def test_products_are_exposed_in_cents(client):
    response = client.get("/api/products/NW-1002")
    assert response.status_code == 200
    assert response.json()["price_cents"] == 4850
    assert response.headers["x-served-by"] == "monolith"


def test_confirmed_order_takes_stock_and_captures_payment(client, gateway):
    before = available(client, "NW-1001")
    response = place(client, ("NW-1001", 1), ("NW-1006", 2))
    assert response.status_code == 202
    order_id = response.json()["order_id"]

    order = client.get(f"/api/orders/{order_id}").json()
    assert order["status"] == "CONFIRMED"
    assert order["total_cents"] == 3400 + 2 * 2250
    assert available(client, "NW-1001") == before - 1
    assert client.get(f"/api/payments/{order_id}").json()["status"] == "CAPTURED"


def test_duplicate_skus_are_merged(client, gateway):
    order_id = place(client, ("NW-1001", 1), ("NW-1001", 2)).json()["order_id"]
    order = client.get(f"/api/orders/{order_id}").json()
    assert order["items"] == [{"sku": "NW-1001", "quantity": 3, "unit_price_cents": 3400}]


def test_out_of_stock_cancels_without_charging(client, gateway):
    order_id = place(client, ("NW-1012", 1)).json()["order_id"]
    order = client.get(f"/api/orders/{order_id}").json()
    assert (order["status"], order["reason"]) == ("CANCELLED", "out_of_stock")
    assert gateway.calls == []


def test_declined_payment_returns_stock(client, gateway):
    gateway.result["code"] = "51"
    before = available(client, "NW-1011")
    order_id = place(client, ("NW-1011", 3)).json()["order_id"]
    order = client.get(f"/api/orders/{order_id}").json()
    assert (order["status"], order["reason"]) == ("CANCELLED", "payment_declined")
    assert available(client, "NW-1011") == before
    assert client.get(f"/api/payments/{order_id}").json()["status"] == "DECLINED"


def test_unknown_sku_is_rejected(client, gateway):
    assert place(client, ("NW-9999", 1)).status_code == 422
