"""Stripe Checkout for invoices. Needs STRIPE_SECRET_KEY; the webhook also needs STRIPE_WEBHOOK_SECRET. No card data touches this app."""

import hashlib
import hmac
import os
import time
from dataclasses import dataclass

import httpx

API = "https://api.stripe.com/v1/checkout/sessions"
TOLERANCE_SECONDS = 300


class StripeError(Exception):
    """A Stripe call failed. The text never includes a key."""


@dataclass(frozen=True)
class StripeConfig:
    secret_key: str
    webhook_secret: str

    @classmethod
    def from_env(cls) -> "StripeConfig | None":
        key = os.environ.get("STRIPE_SECRET_KEY", "").strip()
        return cls(key, os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()) if key else None


def cents(amount: float) -> int:
    return int(round(float(amount) * 100))


def create_checkout(config: StripeConfig, *, amount: float, title: str, tenant_id: str, invoice_id: str, email: str, return_url: str) -> str:
    """A fresh Checkout page for what is still owed. Returns its web address."""
    form = {
        "mode": "payment",
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": "usd",
        "line_items[0][price_data][unit_amount]": str(cents(amount)),
        "line_items[0][price_data][product_data][name]": title[:120] or "Invoice",
        "success_url": f"{return_url}?paid=1",
        "cancel_url": return_url,
        "client_reference_id": invoice_id,
        "metadata[tenant_id]": tenant_id,
        "metadata[invoice_id]": invoice_id,
    }
    if email:
        form["customer_email"] = email
    try:
        response = httpx.post(API, data=form, headers={"Authorization": f"Bearer {config.secret_key}"}, timeout=20)
    except httpx.HTTPError as exc:
        raise StripeError("Stripe could not be reached. Try again in a minute.") from exc
    if response.status_code != 200:
        raise StripeError("Stripe did not accept the payment page request.")
    url = str(response.json().get("url") or "")
    if not url:
        raise StripeError("Stripe did not return a payment page.")
    return url


def valid_stripe_signature(secret: str, header: str, body: bytes, now: float | None = None) -> bool:
    """Stripe signs 't.body' with HMAC-SHA256. Old timestamps are refused so a copied request cannot be replayed."""
    if not secret or not header:
        return False
    parts = dict(item.split("=", 1) for item in header.split(",") if "=" in item)
    stamp = parts.get("t", "")
    if not stamp.isdigit() or abs((now or time.time()) - int(stamp)) > TOLERANCE_SECONDS:
        return False
    good = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(item.split("=", 1)[1], good) for item in header.split(",") if item.startswith("v1="))


def paid_checkout(event: dict) -> dict | None:
    """The tenant, invoice, amount and Stripe id of a finished card payment, or None for any other event."""
    if event.get("type") not in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        return None
    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}
    if obj.get("payment_status") != "paid" or not meta.get("tenant_id") or not meta.get("invoice_id"):
        return None
    return {
        "tenant_id": str(meta["tenant_id"]),
        "invoice_id": str(meta["invoice_id"]),
        "amount": round(int(obj.get("amount_total") or 0) / 100, 2),
        "external_id": str(obj.get("payment_intent") or obj.get("id") or ""),
    }


_LIVE = frozenset({"active", "trialing", "past_due"})
_ENDED = frozenset({"canceled", "unpaid", "incomplete_expired", "incomplete"})
_SUBSCRIPTION_EVENTS = frozenset({"customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"})
_TIER_RANK = {"tier_1": 1, "tier_2": 2, "tier_3": 3}


def subscription_change(event: dict) -> dict | None:
    """Plan change from a Stripe subscription event, or None for any other event."""
    kind = event.get("type")
    if kind not in _SUBSCRIPTION_EVENTS:
        return None
    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}
    return {
        "tenant_id": str(meta.get("tenant_id") or ""),
        "customer_id": str(obj.get("customer") or ""),
        "subscription_id": str(obj.get("id") or ""),
        "price_ids": _price_ids(obj),
        "ended": kind == "customer.subscription.deleted" or str(obj.get("status") or "") in _ENDED,
        "live": str(obj.get("status") or "") in _LIVE or kind == "customer.subscription.created",
    }


def tier_for_prices(price_ids: list[str]) -> str | None:
    """Highest mapped tier among the subscription prices, or None when none match."""
    mapped = [tier_for_price(price_id) for price_id in price_ids]
    known = [tier for tier in mapped if tier]
    if not known:
        return None
    return max(known, key=lambda tier: _TIER_RANK[tier])


def tier_for_price(price_id: str) -> str | None:
    wanted = (price_id or "").strip()
    if not wanted:
        return None
    for env_name, tier in (
        ("STRIPE_PRICE_TIER_1", "tier_1"),
        ("STRIPE_PRICE_TIER_2", "tier_2"),
        ("STRIPE_PRICE_TIER_3", "tier_3"),
    ):
        if os.environ.get(env_name, "").strip() == wanted:
            return tier
    return None


def _price_ids(obj: dict) -> list[str]:
    found: list[str] = []
    items = ((obj.get("items") or {}).get("data")) or []
    for item in items:
        price = item.get("price") or {}
        price_id = price.get("id") if isinstance(price, dict) else price
        if price_id:
            found.append(str(price_id))
    plan = obj.get("plan") or {}
    if isinstance(plan, dict) and plan.get("id"):
        found.append(str(plan["id"]))
    return found
