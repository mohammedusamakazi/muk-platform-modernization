"""Direct client for the LegacyPay gateway.

Phase 0 has no anti-corruption layer: callers get LegacyPay's raw response
codes (``"00"`` approved, ``"51"`` insufficient funds, ...) and store them as-is.
"""

from decimal import Decimal

import httpx

from . import config

APPROVED = "00"
SYSTEM_ERROR = "96"


def charge(reference: str, amount: Decimal) -> dict:
    try:
        response = httpx.post(
            f"{config.LEGACYPAY_URL}/v1/txn",
            data={
                "MERCH_ID": config.LEGACYPAY_MERCHANT_ID,
                "AMT": f"{amount:.2f}",
                "CUR": "USD",
                "REF": reference,
            },
            timeout=5.0,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        return {"RESULT": SYSTEM_ERROR, "MSG": "GATEWAY UNAVAILABLE"}
