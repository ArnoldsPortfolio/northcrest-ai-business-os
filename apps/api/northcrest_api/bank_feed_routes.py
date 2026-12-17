"""Live bank feed through Plaid's hosted sign-in.

The bank login happens on Plaid's page. Transactions flow into the same import and matching as a pasted statement.
"""

import os
import time
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from northcrest_adapters import plaid
from northcrest_adapters.oauth_http import ConnectorError
from northcrest_core.sealed import SealError, seal, sealing_ready, unseal
from northcrest_db.connection_store import ConnectionStore
from northcrest_db.invoicing_store import InvoicingStore
from northcrest_db.session import tenant_connection
from northcrest_invoicing.errors import InvoicingRejected
from northcrest_invoicing.service import InvoiceDesk

from northcrest_api.connection_routes import _dsn, _owner, read_state, sign_state
from northcrest_api.intake_routes import _base_url

router = APIRouter(tags=["bank feed"])


def _config(request: Request) -> plaid.Config:
    config = plaid.Config.from_env(_base_url(request))
    if config is None:
        raise HTTPException(status_code=503, detail="The bank feed is not set up for this app yet. Paste a statement instead.")
    if not sealing_ready():
        raise HTTPException(status_code=503, detail="Connections cannot be stored until CONNECTOR_SECRET is set.")
    return config


@router.get("/v1/bank-feed/status")
def status(request: Request) -> dict:
    user = _owner(request)
    configured = plaid.Config.from_env(_base_url(request)) is not None and sealing_ready()
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        row = ConnectionStore(conn).one("plaid")
    meta = dict((row or {}).get("meta") or {})
    return {"configured": configured, "connected": row is not None and not meta.get("pending"), "last_synced": meta.get("last_synced")}


@router.post("/v1/bank-feed/link")
def link(request: Request) -> dict:
    """Plaid's own sign-in page. The link token waits in a pending row until the person comes back."""
    user = _owner(request)
    config = _config(request)
    state = sign_state(user.tenant_id, user.user_id, "plaid")
    try:
        made = plaid.hosted_link(config, user.user_id, "North Crest", f"{config.redirect_uri}?state={state}")
    except ConnectorError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not made["url"]:
        raise HTTPException(status_code=502, detail="Plaid did not give a sign-in page. Check that hosted sign-in is on for your Plaid account.")
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        ConnectionStore(conn).save("plaid", seal("pending"), "", 3600, "Bank", user.user_id, {"pending": True, "link_token": made["link_token"]})
    return {"url": made["url"]}


@router.get("/v1/bank-feed/callback")
def callback(request: Request, state: str = "") -> RedirectResponse:
    web = os.environ.get("WEB_BASE_URL", "").strip().rstrip("/") or _base_url(request)
    trusted = read_state(state)
    if trusted is None or trusted.get("p") != "plaid":
        raise HTTPException(status_code=400, detail="That sign-in link expired. Start the connection again.")
    config = _config(request)
    with tenant_connection(_dsn(), str(trusted["t"])) as conn:
        row = ConnectionStore(conn).one("plaid")
    pending = dict((row or {}).get("meta") or {})
    if not pending.get("pending") or not pending.get("link_token"):
        return RedirectResponse(f"{web}/settings/setup?bank=failed", status_code=303)
    try:
        access = plaid.exchange(config, plaid.public_token(config, str(pending["link_token"])))
    except ConnectorError:
        return RedirectResponse(f"{web}/settings/setup?bank=failed", status_code=303)
    with tenant_connection(_dsn(), str(trusted["t"])) as conn:
        ConnectionStore(conn).save("plaid", seal(access), "", 10 * 365 * 24 * 3600, "Bank", str(trusted["u"]), {"cursor": ""})
    return RedirectResponse(f"{web}/settings/setup?bank=connected", status_code=303)


@router.post("/v1/bank-feed/sync")
def sync(request: Request) -> dict:
    """Pull new settled transactions and match them like a pasted statement. Repeats are skipped by the import."""
    user = _owner(request)
    config = _config(request)
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            connections = ConnectionStore(conn)
            row = connections.one("plaid")
            meta = dict((row or {}).get("meta") or {})
            if row is None or meta.get("pending"):
                raise HTTPException(status_code=409, detail="No bank is connected yet.")
            pulled = plaid.sync(config, unseal(row["access_token"]), str(meta.get("cursor") or ""))
            text = plaid.statement_text(pulled["added"])
            result = {"added": 0, "matched": 0, "duplicates": 0, "skipped": 0}
            if text:
                try:
                    result = InvoiceDesk(InvoicingStore(conn)).import_bank(user.role, user.user_id, text)["result"]
                except InvoicingRejected:
                    pass
            connections.set_meta("plaid", {**meta, "cursor": pulled["cursor"], "last_synced": datetime.now(timezone.utc).isoformat(), "at": time.time()})
    except (ConnectorError, SealError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {**result, "message": f"{result['added']} new bank lines, {result['matched']} matched automatically."}


@router.post("/v1/bank-feed/disconnect")
def disconnect(request: Request) -> dict:
    user = _owner(request)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        ConnectionStore(conn).remove("plaid")
    return {"message": "Bank disconnected. Lines already imported stay."}
