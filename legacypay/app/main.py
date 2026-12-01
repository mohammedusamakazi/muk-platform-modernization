"""LegacyPay: a simulated third-party card gateway with an awkward, dated API.

It exists so the migration has a realistic external dependency: form-encoded
requests, decimal-string amounts, two-character result codes and noticeable
latency. Northwind does not own this system and cannot change it.

Rules:
* amounts above ``LEGACYPAY_DECLINE_ABOVE`` (default 500.00) are declined with ``51``;
* a repeated ``REF`` returns the original answer (the gateway is idempotent per reference).
"""

import os
import time
import uuid
from decimal import Decimal, InvalidOperation

from fastapi import FastAPI, Form

from .observability import instrument_app, setup_tracing

SERVICE = os.getenv("OTEL_SERVICE_NAME", "legacypay")
DECLINE_ABOVE = Decimal(os.getenv("LEGACYPAY_DECLINE_ABOVE", "500.00"))
LATENCY_S = int(os.getenv("LEGACYPAY_LATENCY_MS", "150")) / 1000

setup_tracing(SERVICE)
app = FastAPI(title="LegacyPay (simulated)")
instrument_app(app, SERVICE)

_answers: dict[str, dict] = {}


def _decide(merchant: str, amount_text: str, currency: str, reference: str) -> dict:
    if not merchant:
        return {"RESULT": "03", "MSG": "INVALID MERCHANT"}
    try:
        amount = Decimal(amount_text)
    except InvalidOperation:
        return {"RESULT": "30", "MSG": "FORMAT ERROR"}
    if currency != "USD":
        return {"RESULT": "12", "MSG": "INVALID TRANSACTION"}
    txn_id = "LP" + uuid.uuid4().hex[:12].upper()
    if amount > DECLINE_ABOVE:
        return {"RESULT": "51", "MSG": "INSUFFICIENT FUNDS", "TXNID": txn_id, "REF": reference}
    return {"RESULT": "00", "MSG": "APPROVED", "TXNID": txn_id, "REF": reference}


@app.post("/v1/txn")
def transaction(
    MERCH_ID: str = Form(""),  # noqa: N803 - the field names are LegacyPay's, not ours
    AMT: str = Form(...),  # noqa: N803
    CUR: str = Form(...),  # noqa: N803
    REF: str = Form(...),  # noqa: N803
) -> dict:
    time.sleep(LATENCY_S)
    if REF not in _answers:
        _answers[REF] = _decide(MERCH_ID, AMT, CUR, REF)
    return _answers[REF]
