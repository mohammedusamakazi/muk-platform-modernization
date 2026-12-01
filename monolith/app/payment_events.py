"""Anti-corruption layer: LegacyPay result codes -> Northwind payment events.

LegacyPay answers with two-character codes (``"00"``, ``"51"``, ...). Nothing
outside this module may depend on them: the published events speak the
domain's language (``PaymentCaptured``, ``PaymentDeclined(insufficient_funds)``).
When payments leaves the monolith in phase 4, this mapping moves with it.
"""

from dataclasses import dataclass

from .models import Payment
from .money import CURRENCY, to_cents

APPROVED = "00"
DECLINE_REASONS = {"51": "insufficient_funds", "05": "do_not_honor"}


@dataclass(frozen=True)
class ChargeOutcome:
    approved: bool
    decline_reason: str | None = None


def translate(result: dict) -> ChargeOutcome:
    code = result.get("RESULT")
    if code == APPROVED:
        return ChargeOutcome(approved=True)
    return ChargeOutcome(approved=False, decline_reason=DECLINE_REASONS.get(code, "provider_error"))


def event_for(outcome: ChargeOutcome, payment: Payment) -> tuple[str, dict]:
    if outcome.approved:
        return "PaymentCaptured", {
            "order_id": payment.order_id,
            "payment_id": payment.id,
            "amount_cents": to_cents(payment.amount),
            "currency": CURRENCY,
        }
    return "PaymentDeclined", {
        "order_id": payment.order_id,
        "payment_id": payment.id,
        "decline_reason": outcome.decline_reason,
    }
