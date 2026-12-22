"""Offer one reusable subscription Checkout page for a company."""

from datetime import datetime, timezone

from northcrest_db.subscription_checkout_store import SubscriptionCheckoutStore

from northcrest_adapters.stripe_billing import ProductSubscriptionBilling
from northcrest_adapters.stripe_pay import StripeError, checkout_is_open, checkout_is_paid


class SubscriptionAlreadyPaid(Exception):
    """The stored Checkout Session already completed, so a second subscription must not start."""


class SubscriptionCheckout:
    def __init__(self, store: SubscriptionCheckoutStore, billing: ProductSubscriptionBilling) -> None:
        self._store = store
        self._billing = billing

    def page_url(self, tenant_id: str, tier: str, customer_id: str, success_url: str, cancel_url: str) -> str:
        with self._store.locked(tenant_id):
            live = self._store.live(tenant_id)
            reused = self._reuse_or_retire(live, tier)
            if reused:
                return reused
            return self._open_new(tenant_id, tier, customer_id, success_url, cancel_url)

    def _reuse_or_retire(self, live: dict | None, tier: str) -> str:
        if live is None:
            return ""
        if live["status"] == "creating" and not live["stripe_session_id"]:
            return ""
        remote = self._billing.retrieve_checkout(str(live["stripe_session_id"]))
        if checkout_is_paid(remote) or str(remote.get("status") or "") == "complete":
            self._store.mark(str(live["id"]), "complete")
            raise SubscriptionAlreadyPaid()
        if live["plan_tier"] == tier and checkout_is_open(remote) and not _expired(remote.get("expires_at") or live.get("expires_at")):
            return str(live["checkout_url"] or remote.get("url") or "")
        self._retire(live, remote)
        return ""

    def _retire(self, live: dict, remote: dict) -> None:
        session_id = str(live["stripe_session_id"])
        if checkout_is_open(remote):
            self._expire_or_follow_payment(session_id)
        self._store.mark(str(live["id"]), "expired")

    def _expire_or_follow_payment(self, session_id: str) -> None:
        try:
            self._billing.expire_checkout(session_id)
        except StripeError:
            latest = self._billing.retrieve_checkout(session_id)
            if checkout_is_paid(latest) or str(latest.get("status") or "") == "complete":
                raise SubscriptionAlreadyPaid() from None
            if checkout_is_open(latest):
                raise

    def _open_new(self, tenant_id: str, tier: str, customer_id: str, success_url: str, cancel_url: str) -> str:
        live = self._store.live(tenant_id)
        row = live if live is not None and live["status"] == "creating" else self._store.begin(tenant_id, self._store.next_generation(tenant_id), tier)
        if str(row["plan_tier"]) != tier:
            self._store.mark(str(row["id"]), "expired")
            row = self._store.begin(tenant_id, self._store.next_generation(tenant_id), tier)
        body = self._billing.checkout_session(
            tier=tier,
            tenant_id=tenant_id,
            customer_id=customer_id,
            success_url=success_url,
            cancel_url=cancel_url,
            generation=str(row["generation"]),
        )
        if checkout_is_paid(body) or str(body.get("status") or "") == "complete":
            self._store.remember_open(str(row["id"]), str(body.get("id") or ""), str(body.get("url") or ""), body.get("expires_at"))
            self._store.mark(str(row["id"]), "complete")
            raise SubscriptionAlreadyPaid()
        url = str(body.get("url") or "")
        if not url.startswith("https://"):
            raise StripeError("Stripe did not return a checkout page.")
        self._store.remember_open(str(row["id"]), str(body.get("id") or ""), url, _expires_at(body))
        return url


def _expired(value) -> bool:
    stamp = _as_datetime(value)
    return stamp is not None and stamp <= datetime.now(timezone.utc)


def _expires_at(body: dict):
    return _as_datetime(body.get("expires_at"))


def _as_datetime(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), timezone.utc)
    return None
