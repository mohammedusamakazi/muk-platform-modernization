"""The anti-corruption layer, tested against a fake LegacyPay over HTTP."""

from urllib.parse import parse_qs

import httpx
import pytest

from app.acl.legacypay import LegacyPayGateway, legacy_amount, translate


def test_amounts_are_sent_as_legacy_decimal_strings():
    assert legacy_amount(74700) == "747.00"
    assert legacy_amount(5) == "0.05"


@pytest.mark.parametrize(
    ("code", "approved", "reason"),
    [("00", True, None), ("51", False, "insufficient_funds"), ("05", False, "do_not_honor"),
     ("96", False, "provider_error"), (None, False, "provider_error")],
)
def test_legacy_codes_become_domain_outcomes(code, approved, reason):
    outcome = translate({"RESULT": code})
    assert (outcome.approved, outcome.decline_reason) == (approved, reason)


def test_charge_speaks_legacypay_on_the_wire():
    seen = {}

    def legacypay(request: httpx.Request) -> httpx.Response:
        seen.update({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
        return httpx.Response(200, json={"RESULT": "00", "TXNID": "LP123"})

    gateway = LegacyPayGateway(
        httpx.Client(transport=httpx.MockTransport(legacypay), base_url="http://lp"), "NWG-0001"
    )
    outcome = gateway.charge("order-1", 3400)
    assert outcome.approved and outcome.provider_ref == "LP123"
    assert seen == {"MERCH_ID": "NWG-0001", "AMT": "34.00", "CUR": "USD", "REF": "order-1"}


def test_unreachable_gateway_is_a_provider_error():
    def down(_request):
        raise httpx.ConnectError("refused")

    gateway = LegacyPayGateway(
        httpx.Client(transport=httpx.MockTransport(down), base_url="http://lp"), "NWG-0001"
    )
    assert gateway.charge("order-1", 100).decline_reason == "provider_error"
