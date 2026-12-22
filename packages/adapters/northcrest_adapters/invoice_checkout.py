"""Offer one reusable Stripe Checkout page for an unpaid invoice."""

from datetime import datetime, timezone

from northcrest_db.invoice_checkout_store import InvoiceCheckoutStore
from northcrest_invoicing.rules import money

from northcrest_adapters.stripe_pay import (
    StripeConfig,
    StripeError,
    cents,
    checkout_is_open,
    checkout_is_paid,
    create_checkout_session,
    expire_checkout,
    retrieve_checkout,
)


class InvoiceAlreadyPaid(Exception):
    """The stored Checkout Session was paid, so a new charge must not be opened."""


class InvoiceCheckout:
    """Reuse the open session, or expire it before offering a new amount."""

    def __init__(self, store: InvoiceCheckoutStore, config: StripeConfig) -> None:
        self._store = store
        self._config = config

    def page_url(self, invoice: dict, *, tenant_id: str, return_url: str) -> str:
        invoice_id = str(invoice["id"])
        self._store.lock_invoice(invoice_id)
        amount = money(invoice["balance_amount"])
        live = self._store.live(invoice_id)
        reused = self._reuse_or_retire(live, amount)
        if reused:
            return reused
        return self._open_new(invoice, tenant_id=tenant_id, return_url=return_url, amount=amount)

    def _reuse_or_retire(self, live: dict | None, amount: float) -> str:
        if live is None:
            return ""
        if live["status"] == "creating" and not live["stripe_session_id"]:
            return ""
        remote = retrieve_checkout(self._config, str(live["stripe_session_id"]))
        if checkout_is_paid(remote):
            self._store.mark(str(live["id"]), "complete")
            raise InvoiceAlreadyPaid()
        if self._still_good(live, remote, amount):
            return str(live["checkout_url"] or remote.get("url") or "")
        self._retire(live, remote)
        return ""

    def _still_good(self, live: dict, remote: dict, amount: float) -> bool:
        if int(live["amount_cents"]) != cents(amount):
            return False
        if not checkout_is_open(remote):
            return False
        expires = remote.get("expires_at") or live.get("expires_at")
        if expires and _expired(expires):
            return False
        return bool(live.get("checkout_url") or remote.get("url"))

    def _retire(self, live: dict, remote: dict) -> None:
        session_id = str(live["stripe_session_id"])
        if checkout_is_open(remote):
            self._expire_or_follow_payment(session_id)
        self._store.mark(str(live["id"]), "expired")

    def _expire_or_follow_payment(self, session_id: str) -> None:
        try:
            expire_checkout(self._config, session_id)
        except StripeError:
            latest = retrieve_checkout(self._config, session_id)
            if checkout_is_paid(latest):
                raise InvoiceAlreadyPaid() from None
            if checkout_is_open(latest):
                raise

    def _open_new(self, invoice: dict, *, tenant_id: str, return_url: str, amount: float) -> str:
        invoice_id = str(invoice["id"])
        live = self._store.live(invoice_id)
        row = live if live is not None and live["status"] == "creating" else self._begin(invoice_id, amount)
        body = create_checkout_session(
            self._config,
            amount=amount,
            title=f"Invoice {invoice.get('number') or ''} {invoice.get('title') or ''}".strip(),
            tenant_id=tenant_id,
            invoice_id=invoice_id,
            email=str(invoice.get("contact_email") or ""),
            return_url=return_url,
            generation=str(row["generation"]),
        )
        if checkout_is_paid(body):
            self._store.remember_open(str(row["id"]), str(body["id"]), str(body.get("url") or ""), _expires_at(body))
            self._store.mark(str(row["id"]), "complete")
            raise InvoiceAlreadyPaid()
        self._store.remember_open(str(row["id"]), str(body["id"]), str(body["url"]), _expires_at(body))
        return str(body["url"])

    def _begin(self, invoice_id: str, amount: float) -> dict:
        generation = self._store.next_generation(invoice_id)
        return self._store.begin(invoice_id, generation, cents(amount))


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
