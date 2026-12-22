"""Stripe create calls reuse a stable Idempotency-Key. Stripe itself is faked."""

import json

import pytest
from northcrest_adapters.stripe_billing import ProductSubscriptionBilling, StripeFormClient
from northcrest_adapters.stripe_http import StripeIdempotencyConflict, stripe_post
from northcrest_adapters.stripe_idempotency import (
    customer_create_key,
    invoice_checkout_key,
    next_generation,
    portal_session_key,
    subscription_checkout_key,
)
from northcrest_adapters.stripe_pay import StripeConfig, StripeError, create_checkout


class _Recorder:
    def __init__(self, replies: list[dict] | None = None) -> None:
        self.calls: list[dict] = []
        self.replies = list(replies or [])

    def __call__(self, url, data=None, headers=None, timeout=None):
        self.calls.append({"url": url, "data": dict(data or {}), "headers": dict(headers or {})})
        payload = self.replies.pop(0) if self.replies else {"id": "obj_1", "url": "https://checkout.stripe.test/c/1", "status": "open"}

        class Response:
            status_code = int(payload.pop("_status", 200))
            _body = payload

            def json(self_inner):
                return dict(self_inner._body)

        return Response()


def test_invoice_checkout_sends_the_same_key_on_retry(monkeypatch) -> None:
    recorder = _Recorder()
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", recorder)
    config = StripeConfig("sk_test_x", "whsec")
    kwargs = dict(amount=40.5, title="Pay test", tenant_id="tenant-a", invoice_id="inv-1", email="", return_url="https://api.test/pay")
    assert create_checkout(config, **kwargs) == "https://checkout.stripe.test/c/1"
    assert create_checkout(config, **kwargs) == "https://checkout.stripe.test/c/1"
    keys = [call["headers"]["Idempotency-Key"] for call in recorder.calls]
    assert keys[0] == keys[1] == invoice_checkout_key("inv-1", 4050)
    assert keys[0] != invoice_checkout_key("inv-1", 4051)
    assert "sk_test_x" not in json.dumps(recorder.calls[0]["data"])


def test_expired_checkout_replay_uses_a_follow_up_key(monkeypatch) -> None:
    recorder = _Recorder(
        [
            {"id": "cs_old", "url": "https://checkout.stripe.test/c/old", "status": "expired"},
            {"id": "cs_new", "url": "https://checkout.stripe.test/c/new", "status": "open"},
        ]
    )
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", recorder)
    url = create_checkout(
        StripeConfig("sk_test_x", "whsec"),
        amount=10,
        title="Pay test",
        tenant_id="tenant-a",
        invoice_id="inv-2",
        email="",
        return_url="https://api.test/pay",
    )
    assert url == "https://checkout.stripe.test/c/new"
    first, second = [call["headers"]["Idempotency-Key"] for call in recorder.calls]
    assert first == invoice_checkout_key("inv-2", 1000)
    assert second == next_generation(first, "cs_old")
    assert first != second


def test_reused_key_with_different_parameters_is_not_retried_as_a_new_create(monkeypatch) -> None:
    recorder = _Recorder([{"_status": 400, "error": {"type": "idempotency_error"}}])
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", recorder)
    with pytest.raises(StripeIdempotencyConflict):
        stripe_post("sk_test_x", "/v1/customers", {"metadata[tenant_id]": "t"}, "cus:t:abcd")
    assert len(recorder.calls) == 1


def test_a_stored_stripe_error_is_raised_and_the_same_key_can_be_retried(monkeypatch) -> None:
    recorder = _Recorder(
        [
            {"_status": 500, "error": {"type": "api_error"}},
            {"id": "cus_1"},
        ]
    )
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", recorder)
    with pytest.raises(StripeError, match="could not finish"):
        stripe_post("sk_test_x", "/v1/customers", {"metadata[tenant_id]": "t"}, "cus:t:abcd")
    body = stripe_post("sk_test_x", "/v1/customers", {"metadata[tenant_id]": "t"}, "cus:t:abcd")
    assert body["id"] == "cus_1"
    assert recorder.calls[0]["headers"]["Idempotency-Key"] == recorder.calls[1]["headers"]["Idempotency-Key"]


def test_subscription_creates_send_derived_keys(monkeypatch) -> None:
    recorder = _Recorder(
        [
            {"id": "cus_made"},
            {"id": "cs_1", "url": "https://checkout.stripe.test/c/pay", "status": "open"},
            {"id": "bps_1", "url": "https://billing.stripe.test/p/session"},
        ]
    )
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", recorder)
    monkeypatch.setenv("STRIPE_PRICE_TIER_2", "price_tier_2")
    billing = ProductSubscriptionBilling(StripeConfig("sk_test_x", "whsec"), StripeFormClient("sk_test_x"))
    customer = billing.create_customer(tenant_id="tenant-a", email="owner@example.test", name="Pine Heating")
    billing.checkout_url(
        tier="tier_2",
        tenant_id="tenant-a",
        customer_id=customer,
        success_url="https://desk.test/ok",
        cancel_url="https://desk.test/cancel",
    )
    billing.portal_url(customer_id=customer, return_url="https://desk.test/settings/plan")
    keys = [call["headers"]["Idempotency-Key"] for call in recorder.calls]
    assert keys[0] == customer_create_key("tenant-a", "owner@example.test", "Pine Heating")
    assert keys[1] == subscription_checkout_key("tenant-a", "tier_2", "cus_made", "https://desk.test/ok", "https://desk.test/cancel")
    assert keys[2] == portal_session_key("cus_made", "https://desk.test/settings/plan")
    assert all(keys)
    assert len(set(keys)) == 3


def test_subscription_checkout_replay_of_an_expired_session_opens_a_new_one(monkeypatch) -> None:
    recorder = _Recorder(
        [
            {"id": "cs_old", "url": "https://checkout.stripe.test/c/old", "status": "expired"},
            {"id": "cs_new", "url": "https://checkout.stripe.test/c/new", "status": "open"},
        ]
    )
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", recorder)
    monkeypatch.setenv("STRIPE_PRICE_TIER_1", "price_tier_1")
    billing = ProductSubscriptionBilling(StripeConfig("sk_test_x", "whsec"), StripeFormClient("sk_test_x"))
    url = billing.checkout_url(
        tier="tier_1",
        tenant_id="tenant-a",
        customer_id="cus_1",
        success_url="https://desk.test/ok",
        cancel_url="https://desk.test/cancel",
    )
    assert url.endswith("/c/new")
    first = subscription_checkout_key("tenant-a", "tier_1", "cus_1", "https://desk.test/ok", "https://desk.test/cancel")
    assert recorder.calls[1]["headers"]["Idempotency-Key"] == next_generation(first, "cs_old")
