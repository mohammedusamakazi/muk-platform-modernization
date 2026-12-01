"""Anti-corruption layer around the LegacyPay gateway.

LegacyPay speaks form-encoded requests, decimal-string amounts and two-character
result codes. This module is the only code that knows that. Everything else in
the payments service works with ``ChargeOutcome``: approved or declined, with a
domain decline reason. Swapping the provider means rewriting this file only.
"""

from dataclasses import dataclass

import httpx

from .. import config

APPROVED = "00"
SYSTEM_ERROR = "96"
DECLINE_REASONS = {"51": "insufficient_funds", "05": "do_not_honor"}


@dataclass(frozen=True)
class ChargeOutcome:
    approved: bool
    decline_reason: str | None = None
    provider_ref: str | None = None


def translate(result: dict) -> ChargeOutcome:
    code = result.get("RESULT")
    if code == APPROVED:
        return ChargeOutcome(approved=True, provider_ref=result.get("TXNID"))
    return ChargeOutcome(
        approved=False,
        decline_reason=DECLINE_REASONS.get(code, "provider_error"),
        provider_ref=result.get("TXNID"),
    )


def legacy_amount(amount_cents: int) -> str:
    """LegacyPay wants dollars as a decimal string: 74700 -> "747.00"."""
    return f"{amount_cents // 100}.{amount_cents % 100:02d}"


class LegacyPayGateway:
    def __init__(self, http: httpx.Client, merchant_id: str) -> None:
        self._http = http
        self._merchant_id = merchant_id

    def charge(self, reference: str, amount_cents: int) -> ChargeOutcome:
        """Charge once per reference (LegacyPay is idempotent on REF, so retries are safe)."""
        try:
            response = self._http.post(
                "/v1/txn",
                data={
                    "MERCH_ID": self._merchant_id,
                    "AMT": legacy_amount(amount_cents),
                    "CUR": "USD",
                    "REF": reference,
                },
            )
            response.raise_for_status()
            result = response.json()
        except httpx.HTTPError:
            result = {"RESULT": SYSTEM_ERROR}
        return translate(result)


_default = LegacyPayGateway(
    httpx.Client(base_url=config.LEGACYPAY_URL, timeout=5.0), config.LEGACYPAY_MERCHANT_ID
)
charge = _default.charge
