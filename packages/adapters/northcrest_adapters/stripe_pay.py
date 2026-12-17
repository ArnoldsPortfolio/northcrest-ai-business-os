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
