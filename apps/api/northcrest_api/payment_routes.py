"""Online card payments. The pay page is public: a private token finds the invoice, and Stripe's signature proves a webhook is real."""

import json
import logging
import os
from datetime import datetime, timezone

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from northcrest_adapters.invoice_checkout import InvoiceAlreadyPaid, InvoiceCheckout
from northcrest_adapters.stripe_pay import (
    StripeConfig,
    StripeError,
    paid_checkout,
    subscription_change,
    subscription_checkout,
    subscription_payment_failed,
    valid_stripe_signature,
)
from northcrest_adapters.subscription_lifecycle import SubscriptionLifecycle
from northcrest_db.entitlement_store import PlatformEntitlementStore
from northcrest_db.invoice_checkout_store import InvoiceCheckoutStore
from northcrest_db.invoicing_store import InvoicingStore
from northcrest_db.session import tenant_connection
from northcrest_db.stripe_event_log import StripeEventLog
from northcrest_invoicing.errors import InvoicingRejected
from northcrest_invoicing.pay_page import invoice_pay_html
from northcrest_invoicing.receivable_actions import ReceivableActions
from psycopg.rows import dict_row

from northcrest_api.intake_routes import _base_url

router = APIRouter(tags=["payments"])
MAX_BODY = 256 * 1024
log = logging.getLogger(__name__)


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url


def _page(title: str, text: str, status: int = 200) -> HTMLResponse:
    html = (
        "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>Pay invoice</title>"
        "<body style='font-family:system-ui;max-width:28rem;margin:4rem auto;padding:0 1rem;color:#0f172a'>"
        f"<h1 style='font-size:1.25rem'>{title}</h1><p style='color:#475569'>{text}</p>"
    )
    return HTMLResponse(html, status_code=status)


def _invoice_page(company: str, invoice: dict, note: str, status: int = 200) -> HTMLResponse:
    html, code = invoice_pay_html(company, invoice, note, status)
    return HTMLResponse(html, status_code=code)


def _resolve(token: str) -> dict | None:
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        return conn.execute("SELECT * FROM app_resolve_pay_token(%s)", (token,)).fetchone()


@router.get("/v1/pay/{token}")
def pay(token: str, request: Request, paid: str = ""):
    """What the customer opens from the invoice email: the open card page for what is still owed."""
    if len(token) < 20 or len(token) > 80:
        return _page("Link not found", "Check the link in your email, or ask the company to resend it.", 404)
    found = _resolve(token)
    if found is None:
        return _page("Link not found", "Check the link in your email, or ask the company to resend it.", 404)
    if paid:
        return _page("Thank you", "Your payment was received. A receipt comes from Stripe by email.")
    config = StripeConfig.from_env()
    here = f"{_base_url(request)}/v1/pay/{token}"
    try:
        with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
            store = InvoicingStore(conn)
            inv = store.receivable(str(found["invoice_id"]))
            company = store.company_name()
            blocked = _blocked_pay_page(inv, company, config)
            if blocked is not None:
                return blocked
            url = InvoiceCheckout(InvoiceCheckoutStore(conn), config).page_url(
                inv,
                tenant_id=str(found["tenant_id"]),
                return_url=here,
            )
    except InvoiceAlreadyPaid:
        return _page("Thank you", "Your payment was received. A receipt comes from Stripe by email.")
    except StripeError:
        return _page("Payment page unavailable", "We could not open the payment page. Try again in a minute.", 502)
    return RedirectResponse(url, status_code=303)


def _blocked_pay_page(inv: dict | None, company: str, config: StripeConfig | None):
    if inv is None or inv.get("status") in ("draft", "paid"):
        return _page("Nothing to pay", "This invoice is already paid or is not open.")
    if inv.get("status") == "disputed":
        return _page("On hold", "This invoice is being reviewed. The company will be in touch.")
    if config is None:
        return _invoice_page(company, inv, "Online payment is not turned on. Please contact the company to pay this invoice another way.")
    return None


@router.post("/v1/webhooks/stripe")
async def stripe_webhook(request: Request) -> dict:
    body = await request.body()
    _require_signature(request, body)
    try:
        event = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Bad body") from None
    return _with_idempotency(event)


def _require_signature(request: Request, body: bytes) -> None:
    config = StripeConfig.from_env()
    if config is None or not config.webhook_secret:
        raise HTTPException(status_code=503, detail="Stripe is not set up")
    if len(body) > MAX_BODY or not valid_stripe_signature(config.webhook_secret, request.headers.get("stripe-signature", ""), body):
        raise HTTPException(status_code=400, detail="Bad signature")


def _with_idempotency(event: dict) -> dict:
    event_id = str(event.get("id") or "").strip()
    if len(event_id) > 255:
        raise HTTPException(status_code=400, detail="Bad body")
    logbook = _event_log() if event_id else None
    claimed = logbook.claim(event_id, str(event.get("type") or "")) if logbook is not None else None
    if claimed is not None and claimed.state == "done":
        return {"ok": True, "result": "duplicate"}
    if claimed is not None and claimed.state == "busy":
        raise HTTPException(status_code=409, detail="Stripe event is still being processed")
    try:
        result = _dispatch(event)
    except Exception:
        if logbook is not None and claimed is not None:
            logbook.release(event_id, claimed.token)
        raise
    if logbook is not None and claimed is not None:
        logbook.finish(event_id, str(result.get("result") or "ok"), claimed.token)
    return result


def apply_paid(paid: dict) -> str:
    """Record the card payment once. A repeat delivery from Stripe changes nothing."""
    now = datetime.now(timezone.utc)
    with tenant_connection(_dsn(), paid["tenant_id"]) as conn:
        store = InvoicingStore(conn)
        inv = store.receivable(paid["invoice_id"])
        if inv is None:
            log.warning("stripe payment for a missing invoice")
            return "missing"
        added = store.add_payment(
            paid["invoice_id"],
            {
                "amount": paid["amount"],
                "status": "succeeded",
                "kind": "payment",
                "method": "card",
                "note": "Paid online",
                "received_on": now.date(),
                "external_id": paid["external_id"] or None,
            },
        )
        if not added:
            return "duplicate"
        try:
            ReceivableActions(store, now).apply_amount(None, inv, paid["amount"], f"Card payment of ${paid['amount']:,.2f} through Stripe", automated=True)
        except InvoicingRejected as exc:
            store.add_event("customer", paid["invoice_id"], "Payment needs review", str(exc), None, True)
            return "review"
    return "recorded"


def _dispatch(event: dict) -> dict:
    paid = paid_checkout(event)
    if paid is not None:
        return {"ok": True, "result": apply_paid(paid)}
    change = subscription_checkout(event) or subscription_change(event) or subscription_payment_failed(event)
    if change is None:
        return {"ok": True}
    return {"ok": True, "result": apply_subscription(change)}


def apply_subscription(change: dict) -> str:
    """Set the company's plan from a signed subscription event. Cancel drops it back to pilot."""
    from northcrest_api.main import settings

    return SubscriptionLifecycle(PlatformEntitlementStore(settings().platform_url)).apply(change)


def _event_log() -> StripeEventLog:
    from northcrest_api.main import settings

    return StripeEventLog(settings().platform_url)


def stripe_ready() -> bool:
    return bool(os.environ.get("STRIPE_SECRET_KEY", "").strip() and os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip())
