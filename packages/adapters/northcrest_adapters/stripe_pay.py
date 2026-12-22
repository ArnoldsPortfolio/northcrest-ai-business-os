"""Stripe Checkout for invoices. Needs STRIPE_SECRET_KEY; the webhook also needs STRIPE_WEBHOOK_SECRET. No card data touches this app."""

import hashlib
import hmac
import os
import time
from dataclasses import dataclass

from northcrest_adapters.stripe_http import StripeError, stripe_get, stripe_post
from northcrest_adapters.stripe_idempotency import invoice_checkout_key, next_generation

TOLERANCE_SECONDS = 300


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


def create_checkout(
    config: StripeConfig,
    *,
    amount: float,
    title: str,
    tenant_id: str,
    invoice_id: str,
    email: str,
    return_url: str,
    generation: str = "",
) -> str:
    """A Checkout page for what is still owed. Returns its web address. Retries reuse the same Idempotency-Key."""
    return str(
        create_checkout_session(
            config,
            amount=amount,
            title=title,
            tenant_id=tenant_id,
            invoice_id=invoice_id,
            email=email,
            return_url=return_url,
            generation=generation,
        )["url"]
    )


def create_checkout_session(
    config: StripeConfig,
    *,
    amount: float,
    title: str,
    tenant_id: str,
    invoice_id: str,
    email: str,
    return_url: str,
    generation: str = "",
) -> dict:
    """Create one invoice Checkout Session and return Stripe's body, including id, url, status, and expires_at."""
    form = _invoice_form(amount=amount, title=title, tenant_id=tenant_id, invoice_id=invoice_id, email=email, return_url=return_url)
    key = invoice_checkout_key(invoice_id, cents(amount), generation)
    body = stripe_post(config.secret_key, "/v1/checkout/sessions", form, key)
    if _replayed_unusable(body):
        body = stripe_post(config.secret_key, "/v1/checkout/sessions", form, next_generation(key, str(body.get("id") or "")))
    url = str(body.get("url") or "")
    session_id = str(body.get("id") or "")
    if not url or not session_id:
        raise StripeError("Stripe did not return a payment page.")
    return body


def retrieve_checkout(config: StripeConfig, session_id: str) -> dict:
    if not session_id:
        raise StripeError("Stripe did not return a payment page.")
    return stripe_get(config.secret_key, f"/v1/checkout/sessions/{session_id}")


def expire_checkout(config: StripeConfig, session_id: str) -> dict:
    """Expire an open Checkout Session. A session that is already paid cannot be expired."""
    if not session_id:
        raise StripeError("Stripe did not return a payment page.")
    return stripe_post(config.secret_key, f"/v1/checkout/sessions/{session_id}/expire", {}, f"expire:{session_id}")


def checkout_is_paid(body: dict) -> bool:
    return str(body.get("payment_status") or "") == "paid" or str(body.get("status") or "") == "complete"


def checkout_is_open(body: dict) -> bool:
    return str(body.get("status") or "") == "open" and not checkout_is_paid(body)


def _invoice_form(*, amount: float, title: str, tenant_id: str, invoice_id: str, email: str, return_url: str) -> dict[str, str]:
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
    return form


def _replayed_unusable(body: dict) -> bool:
    """Stripe may replay a saved Checkout Session that has since expired."""
    return str(body.get("status") or "") == "expired"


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


_LIVE = frozenset({"active", "trialing"})
_PAST_DUE = frozenset({"past_due"})
_HOLD = frozenset({"incomplete"})
_ENDED = frozenset({"canceled", "unpaid", "incomplete_expired"})
_SUBSCRIPTION_EVENTS = frozenset({"customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"})
_TIER_RANK = {"tier_1": 1, "tier_2": 2, "tier_3": 3}
_CHECKOUT_EVENTS = frozenset({"checkout.session.completed", "checkout.session.async_payment_succeeded"})


def subscription_change(event: dict) -> dict | None:
    """Plan change from a Stripe subscription event, or None for any other event."""
    kind = event.get("type")
    if kind not in _SUBSCRIPTION_EVENTS:
        return None
    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}
    status = str(obj.get("status") or "")
    ended = kind == "customer.subscription.deleted" or status in _ENDED
    reported = "canceled" if kind == "customer.subscription.deleted" else status
    return {
        "tenant_id": str(meta.get("tenant_id") or ""),
        "customer_id": _stripe_id(obj.get("customer")),
        "subscription_id": str(obj.get("id") or ""),
        "price_ids": _price_ids(obj),
        "plan_tier": _paid_tier(meta.get("plan_tier")),
        "ended": ended,
        "past_due": status in _PAST_DUE and not ended,
        "hold": status in _HOLD and not ended,
        "live": status in _LIVE and not ended,
        "status": reported,
    }


def subscription_checkout(event: dict) -> dict | None:
    """A finished product Checkout session, or None for an invoice payment or any other event."""
    if event.get("type") not in _CHECKOUT_EVENTS:
        return None
    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}
    if obj.get("mode") != "subscription" or meta.get("invoice_id"):
        return None
    ready = str(obj.get("status") or "complete") == "complete" and obj.get("payment_status") in ("paid", "no_payment_required")
    status = "trialing" if obj.get("payment_status") == "no_payment_required" else "active"
    return {
        "tenant_id": str(meta.get("tenant_id") or obj.get("client_reference_id") or ""),
        "customer_id": _stripe_id(obj.get("customer")),
        "subscription_id": _stripe_id(obj.get("subscription")),
        "price_ids": _price_ids(obj),
        "plan_tier": _paid_tier(meta.get("plan_tier")),
        "ended": False,
        "past_due": False,
        "hold": not ready,
        "live": ready,
        "status": status if ready else "incomplete",
    }


def subscription_payment_failed(event: dict) -> dict | None:
    """A failed subscription invoice, or None for a one-off invoice or any other event."""
    if event.get("type") != "invoice.payment_failed":
        return None
    obj = (event.get("data") or {}).get("object") or {}
    subscription_id = _subscription_id(obj)
    if not subscription_id:
        return None
    meta = obj.get("metadata") or {}
    parent = ((obj.get("parent") or {}).get("subscription_details") or {}).get("metadata") or {}
    return {
        "tenant_id": str(meta.get("tenant_id") or parent.get("tenant_id") or ""),
        "customer_id": _stripe_id(obj.get("customer")),
        "subscription_id": subscription_id,
        "price_ids": _price_ids(obj),
        "plan_tier": _paid_tier(meta.get("plan_tier") or parent.get("plan_tier")),
        "ended": False,
        "past_due": True,
        "hold": False,
        "live": False,
        "status": "past_due",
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


def _paid_tier(value) -> str:
    text = str(value or "").strip()
    return text if text in _TIER_RANK else ""


def _stripe_id(value) -> str:
    if isinstance(value, dict):
        return str(value.get("id") or "")
    return str(value or "")


def _subscription_id(obj: dict) -> str:
    direct = _stripe_id(obj.get("subscription"))
    if direct:
        return direct
    parent = (obj.get("parent") or {}).get("subscription_details") or {}
    return _stripe_id(parent.get("subscription"))


def _price_ids(obj: dict) -> list[str]:
    found: list[str] = []
    groups = (
        ((obj.get("items") or {}).get("data")) or [],
        ((obj.get("lines") or {}).get("data")) or [],
    )
    for items in groups:
        for item in items:
            price = item.get("price") or {}
            price_id = price.get("id") if isinstance(price, dict) else price
            if price_id:
                found.append(str(price_id))
    plan = obj.get("plan") or {}
    if isinstance(plan, dict) and plan.get("id"):
        found.append(str(plan["id"]))
    return found
