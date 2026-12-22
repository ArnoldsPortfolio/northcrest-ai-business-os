"""Stable Stripe Idempotency-Key values for create calls. Keys are derived before the request and reused on retry."""

from __future__ import annotations

import hashlib
import time

# Stripe API v1 keeps a key for at least 24 hours, then may drop it. After that, reuse can create a new object.
KEY_RETENTION_SECONDS = 24 * 60 * 60
# Billing Portal sessions expire quickly. A new logical open after this window uses a new key.
PORTAL_WINDOW_SECONDS = 30 * 60
_MAX_KEY = 255


def invoice_checkout_key(invoice_id: str, amount_cents: int, generation: str = "") -> str:
    """One invoice Checkout create for this amount. Generation changes after an expired replay."""
    return _fit("inv-pay", invoice_id, str(amount_cents), generation)


def customer_create_key(tenant_id: str, email: str, name: str) -> str:
    """One Stripe customer create for this company and the profile used on that create."""
    profile = hashlib.sha256(f"{email}\n{name}".encode()).hexdigest()[:16]
    return _fit("cus", tenant_id, profile)


def subscription_checkout_key(tenant_id: str, tier: str, customer_id: str, success_url: str, cancel_url: str, generation: str = "") -> str:
    """One subscription Checkout create for this company, plan, and return addresses."""
    urls = hashlib.sha256(f"{success_url}\n{cancel_url}".encode()).hexdigest()[:16]
    return _fit("sub-pay", tenant_id, tier, customer_id, urls, generation)


def portal_session_key(customer_id: str, return_url: str, now: float | None = None) -> str:
    """One portal open for this customer in the current half-hour window, so a retry reuses the key."""
    window = str(int((now if now is not None else time.time()) // PORTAL_WINDOW_SECONDS))
    digest = hashlib.sha256(return_url.encode()).hexdigest()[:16]
    return _fit("portal", customer_id, digest, window)


def next_generation(prior_key: str, replayed_id: str) -> str:
    """A follow-up key after Stripe replayed an expired session or a stored error for the prior key."""
    return _fit(prior_key, "after", replayed_id or "expired")


def _fit(*parts: str) -> str:
    cleaned = [str(part).strip() for part in parts if str(part).strip()]
    key = ":".join(cleaned)
    if 0 < len(key) <= _MAX_KEY:
        return key
    return hashlib.sha256(key.encode()).hexdigest()
