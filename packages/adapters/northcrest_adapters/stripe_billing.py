"""Stripe Checkout and Billing Portal for the product subscription. No card data is stored here."""

import os
from typing import Protocol

from northcrest_core.subscription import PAID_TIERS

from northcrest_adapters.stripe_http import StripeError, stripe_get, stripe_post
from northcrest_adapters.stripe_idempotency import customer_create_key, next_generation, portal_session_key, subscription_checkout_key
from northcrest_adapters.stripe_pay import StripeConfig

_PRICE_ENV = {
    "tier_1": "STRIPE_PRICE_TIER_1",
    "tier_2": "STRIPE_PRICE_TIER_2",
    "tier_3": "STRIPE_PRICE_TIER_3",
}


class PlanNotConfigured(StripeError):
    """The requested tier has no Stripe price id in the environment."""


class StripeFormClient:
    """One POST to Stripe's form API. The secret stays in the header."""

    def __init__(self, secret_key: str) -> None:
        self._secret_key = secret_key

    def post(self, path: str, form: dict[str, str], idempotency_key: str = "") -> dict:
        return stripe_post(self._secret_key, path, form, idempotency_key)

    def get(self, path: str) -> dict:
        return stripe_get(self._secret_key, path)


class StripePoster(Protocol):
    def post(self, path: str, form: dict[str, str], idempotency_key: str = "") -> dict: ...

    def get(self, path: str) -> dict: ...


class ProductSubscriptionBilling:
    """Opens a subscription Checkout page or the billing portal for one company."""

    def __init__(self, config: StripeConfig, client: StripePoster | None = None) -> None:
        self._client = client or StripeFormClient(config.secret_key)

    def configured_prices(self) -> dict[str, bool]:
        return {tier: bool(self._price(tier)) for tier in PAID_TIERS}

    def create_customer(self, *, tenant_id: str, email: str, name: str) -> str:
        form = {"metadata[tenant_id]": tenant_id}
        if email:
            form["email"] = email
        if name:
            form["name"] = name[:200]
        data = self._client.post("/v1/customers", form, customer_create_key(tenant_id, email, name))
        customer_id = str(data.get("id") or "")
        if not customer_id or len(customer_id) > 255:
            raise StripeError("Stripe did not return a customer.")
        return customer_id

    def checkout_url(self, *, tier: str, tenant_id: str, customer_id: str, success_url: str, cancel_url: str, generation: str = "") -> str:
        return _page_url(
            self.checkout_session(
                tier=tier,
                tenant_id=tenant_id,
                customer_id=customer_id,
                success_url=success_url,
                cancel_url=cancel_url,
                generation=generation,
            ),
            "Stripe did not return a checkout page.",
        )

    def checkout_session(
        self,
        *,
        tier: str,
        tenant_id: str,
        customer_id: str,
        success_url: str,
        cancel_url: str,
        generation: str = "",
    ) -> dict:
        price = self._require_price(tier)
        form = {
            "mode": "subscription",
            "customer": customer_id,
            "client_reference_id": tenant_id,
            "line_items[0][price]": price,
            "line_items[0][quantity]": "1",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "metadata[tenant_id]": tenant_id,
            "metadata[plan_tier]": tier,
            "subscription_data[metadata][tenant_id]": tenant_id,
            "subscription_data[metadata][plan_tier]": tier,
        }
        key = subscription_checkout_key(tenant_id, tier, customer_id, success_url, cancel_url, generation)
        body = self._client.post("/v1/checkout/sessions", form, key)
        if str(body.get("status") or "") == "expired":
            body = self._client.post("/v1/checkout/sessions", form, next_generation(key, str(body.get("id") or "")))
        return body

    def retrieve_checkout(self, session_id: str) -> dict:
        return self._client.get(f"/v1/checkout/sessions/{session_id}")

    def expire_checkout(self, session_id: str) -> dict:
        return self._client.post(f"/v1/checkout/sessions/{session_id}/expire", {}, f"expire:{session_id}")

    def portal_url(self, *, customer_id: str, return_url: str) -> str:
        if not customer_id:
            raise StripeError("This company has no billing account yet.")
        form = {"customer": customer_id, "return_url": return_url}
        key = portal_session_key(customer_id, return_url)
        body = self._client.post("/v1/billing_portal/sessions", form, key)
        url = str(body.get("url") or "")
        if url.startswith("https://"):
            return url
        body = self._client.post("/v1/billing_portal/sessions", form, next_generation(key, str(body.get("id") or "expired")))
        return _page_url(body, "Stripe did not return a billing page.")

    def _require_price(self, tier: str) -> str:
        if tier not in PAID_TIERS:
            raise PlanNotConfigured("Choose Starter, Growth, or Pro.")
        price = self._price(tier)
        if not price:
            raise PlanNotConfigured("This plan is not available for checkout yet.")
        return price

    def _price(self, tier: str) -> str:
        return os.environ.get(_PRICE_ENV.get(tier, ""), "").strip()


def _page_url(body: dict, failure: str) -> str:
    url = str(body.get("url") or "")
    if not url.startswith("https://"):
        raise StripeError(failure)
    return url
