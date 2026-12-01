from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def charge(amount, ref="order-1", currency="USD"):
    data = {"MERCH_ID": "NWG-0001", "AMT": amount, "CUR": currency, "REF": ref}
    return client.post("/v1/txn", data=data).json()


def test_small_amounts_are_approved():
    assert charge("49.99", ref="a")["RESULT"] == "00"


def test_large_amounts_are_declined_with_51():
    assert charge("747.00", ref="b")["RESULT"] == "51"


def test_same_reference_returns_same_answer():
    first = charge("10.00", ref="c")
    assert charge("10.00", ref="c") == first


def test_bad_amount_is_a_format_error():
    assert charge("ten dollars", ref="d")["RESULT"] == "30"
