"""Stripe Checkout and Billing Portal for the product subscription. No card data is stored here."""

import os
from typing import Protocol

import httpx
from northcrest_core.subscription import PAID_TIERS

from northcrest_adapters.stripe_pay import StripeConfig, StripeError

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

    def post(self, path: str, form: dict[str, str]) -> dict:
        try:
            response = httpx.post(
                f"https://api.stripe.com{path}",
                data=form,
                headers={"Authorization": f"Bearer {self._secret_key}"},
                timeout=20,
            )
        except httpx.HTTPError as exc:
            raise StripeError("Stripe could not be reached. Try again in a minute.") from exc
        if response.status_code != 200:
            raise StripeError("Stripe did not accept the request.")
        body = response.json()
        if not isinstance(body, dict):
            raise StripeError("Stripe did not return a usable response.")
        return body


class StripePoster(Protocol):
    def post(self, path: str, form: dict[str, str]) -> dict: ...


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
        data = self._client.post("/v1/customers", form)
        customer_id = str(data.get("id") or "")
        if not customer_id or len(customer_id) > 255:
            raise StripeError("Stripe did not return a customer.")
        return customer_id

    def checkout_url(self, *, tier: str, tenant_id: str, customer_id: str, success_url: str, cancel_url: str) -> str:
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
        return _page_url(self._client.post("/v1/checkout/sessions", form), "Stripe did not return a checkout page.")

    def portal_url(self, *, customer_id: str, return_url: str) -> str:
        if not customer_id:
            raise StripeError("This company has no billing account yet.")
        form = {"customer": customer_id, "return_url": return_url}
        return _page_url(self._client.post("/v1/billing_portal/sessions", form), "Stripe did not return a billing page.")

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
