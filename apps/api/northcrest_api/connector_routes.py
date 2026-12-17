"""More one-click connections: Salesforce and Jobber (read contacts into the import checks) and QuickBooks (send invoices and payments).

Same pattern as HubSpot: a signed 10-minute sign-in link, tokens sealed with CONNECTOR_SECRET, secrets never returned.
"""

import os
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from northcrest_adapters import jobber, quickbooks, salesforce
from northcrest_adapters.oauth_http import ConnectorError
from northcrest_core.sealed import SealError, seal, sealing_ready, unseal
from northcrest_db.connection_store import ConnectionStore
from northcrest_db.invoicing_store import InvoicingStore
from northcrest_db.session import tenant_connection
from northcrest_imports.crm import records_csv
from northcrest_imports.fields import ROW_CAP
from northcrest_invoicing.rules import money

from northcrest_api.connection_routes import _dsn, _office, _owner, read_state, sign_state
from northcrest_api.intake_routes import _base_url

router = APIRouter(tags=["connections"])
IMPORTERS = {"salesforce": (salesforce, "Salesforce", "salesforce"), "jobber": (jobber, "Jobber", "jobber")}
PROVIDERS = {**IMPORTERS, "quickbooks": (quickbooks, "QuickBooks", "quickbooks")}
SYNC_BATCH = 25


def _module(provider: str):
    if provider not in PROVIDERS:
        raise HTTPException(status_code=404, detail="Unknown connection")
    return PROVIDERS[provider]


def _config(provider: str, request: Request):
    module, name, _ = _module(provider)
    config = module.Config.from_env(_base_url(request))
    if config is None:
        raise HTTPException(status_code=503, detail=f"{name} is not set up for this app yet.")
    if not sealing_ready():
        raise HTTPException(status_code=503, detail="Connections cannot be stored until CONNECTOR_SECRET is set.")
    return config


def provider_status(request: Request) -> list[dict]:
    """The picker's view of these providers: is the app set up for it, and has this company connected."""
    ready = sealing_ready()
    return [
        {"provider": key, "name": name, "configured": ready and module.Config.from_env(_base_url(request)) is not None}
        for key, (module, name, _) in PROVIDERS.items()
    ]


@router.post("/v1/connections/{provider}/start")
def start(provider: str, request: Request) -> dict:
    user = _owner(request)
    module = _module(provider)[0]
    return {"url": module.authorize_url(_config(provider, request), sign_state(user.tenant_id, user.user_id, provider))}


@router.get("/v1/connections/{provider}/callback")
def callback(provider: str, request: Request, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    module, name, _ = _module(provider)
    web = os.environ.get("WEB_BASE_URL", "").strip().rstrip("/") or _base_url(request)
    back = "/settings/setup" if provider == "quickbooks" else "/import"
    trusted = read_state(state)
    if trusted is None or trusted.get("p") != provider:
        raise HTTPException(status_code=400, detail="That sign-in link expired. Start the connection again.")
    if error or not code:
        return RedirectResponse(f"{web}{back}?connected=cancelled", status_code=303)
    config = _config(provider, request)
    try:
        tokens = module.exchange_code(config, code, dict(request.query_params))
    except ConnectorError:
        return RedirectResponse(f"{web}{back}?connected=failed", status_code=303)
    with tenant_connection(_dsn(), str(trusted["t"])) as conn:
        ConnectionStore(conn).save(
            provider, seal(tokens["access_token"]), seal(tokens["refresh_token"]), tokens["expires_in"], name, str(trusted["u"]), tokens.get("meta")
        )
    return RedirectResponse(f"{web}{back}?connected={provider}", status_code=303)


@router.post("/v1/connections/{provider}/disconnect")
def disconnect(provider: str, request: Request) -> dict:
    user = _owner(request)
    name = _module(provider)[1]
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        ConnectionStore(conn).remove(provider)
    return {"message": f"{name} disconnected. Records already brought in stay."}


def live_token(store: ConnectionStore, provider: str, config) -> tuple[str, dict]:
    """The access token, refreshed first when it is about to run out."""
    module = _module(provider)[0]
    row = store.one(provider)
    if row is None:
        raise HTTPException(status_code=409, detail=f"{_module(provider)[1]} is not connected yet.")
    token = unseal(row["access_token"])
    if row["expires_at"] is not None and row["expires_at"].timestamp() < time.time() + 60:
        fresh = module.refresh(config, unseal(row["refresh_token"]))
        store.update_tokens(provider, seal(fresh["access_token"]), seal(fresh["refresh_token"]) if fresh["refresh_token"] else "", fresh["expires_in"])
        token = fresh["access_token"]
    return token, dict(row["meta"] or {})


@router.get("/v1/connections/{provider}/export")
def export(provider: str, request: Request) -> Response:
    """The connected account's people as the CSV a person would export, ready for the same checks."""
    user = _office(request)
    if provider not in IMPORTERS:
        raise HTTPException(status_code=404, detail="This connection does not bring people in")
    module, _, prefix = IMPORTERS[provider]
    config = _config(provider, request)
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            token, meta = live_token(ConnectionStore(conn), provider, config)
        records = module.fetch_records(token, meta, ROW_CAP)
    except (ConnectorError, SealError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return Response(records_csv(records, prefix), media_type="text/csv")


# QuickBooks ----------------------------------------------------------------------------------------


def push_one(config, token: str, realm: str, inv: dict) -> tuple[str, bool]:
    """Give QuickBooks the customer, the invoice and, when paid, the payment. Returns the QuickBooks id and whether the payment went too."""
    customer = quickbooks.ensure_customer(
        config, token, realm, str(inv.get("contact_name") or ""), str(inv.get("contact_email") or ""), str(inv.get("contact_phone") or "")
    )
    if not customer:
        raise ConnectorError("QuickBooks did not make the customer.")
    invoice_id = str(inv.get("quickbooks_id") or "") or quickbooks.create_invoice(
        config, token, realm, customer, {**inv, "total_amount": money(inv["total_amount"])}
    )
    if not invoice_id:
        raise ConnectorError("QuickBooks did not make the invoice.")
    paid = bool(inv.get("quickbooks_paid"))
    if inv.get("status") == "paid" and not paid:
        quickbooks.create_payment(config, token, realm, customer, invoice_id, money(inv["total_amount"]))
        paid = True
    return invoice_id, paid


@router.post("/v1/connections/quickbooks/sync")
def quickbooks_sync(request: Request) -> dict:
    """Send the next batch of invoices that QuickBooks does not have yet. Safe to press again: sent invoices are never sent twice."""
    user = _owner(request)
    config = _config("quickbooks", request)
    sent = failed = 0
    problem = ""
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            token, meta = live_token(ConnectionStore(conn), "quickbooks", config)
            store = InvoicingStore(conn)
            realm = str(meta.get("realm_id") or "")
            if not realm:
                raise HTTPException(status_code=409, detail="QuickBooks is missing its company. Disconnect and connect again.")
            for inv in store.unsynced_receivables(SYNC_BATCH):
                try:
                    qb_id, paid = push_one(config, token, realm, inv)
                except ConnectorError as exc:
                    failed, problem = failed + 1, str(exc)
                    continue
                store.update_receivable(str(inv["id"]), {"quickbooks_id": qb_id, "quickbooks_paid": paid})
                store.add_event(
                    "customer",
                    str(inv["id"]),
                    "Sent to QuickBooks",
                    "Invoice and payment shared with QuickBooks." if paid else "Invoice shared with QuickBooks.",
                    user.user_id,
                )
                sent += 1
            remaining = len(store.unsynced_receivables(1))
    except (ConnectorError, SealError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    message = (
        f"Sent {sent} to QuickBooks." + (f" {failed} failed: {problem}" if failed else "") + (" Press again to send more." if remaining and not failed else "")
    )
    return {"sent": sent, "failed": failed, "message": message}
