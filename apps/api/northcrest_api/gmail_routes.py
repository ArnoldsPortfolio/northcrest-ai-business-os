"""Connect Gmail to the email dashboard. Owners connect and disconnect. Owners and dispatchers can sync.

Sync and disconnect here serve every connected mailbox (Gmail or Outlook) through `mailbox`."""

import os

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import RedirectResponse
from northcrest_adapters import gmail
from northcrest_adapters.gmail import GmailClient, GmailError
from northcrest_core.sealed import sealing_ready
from northcrest_db.mail_store import MailNotFound, MailRejected
from northcrest_db.session import tenant_connection

from northcrest_api import gmail_service, mailbox
from northcrest_api.connection_routes import read_state, sign_state
from northcrest_api.intake_routes import _base_url

router = APIRouter(prefix="/v1/mail", tags=["mail"])

OFFICE = {"owner", "admin", "dispatcher", "platform_admin"}
CONNECTORS = {"owner", "platform_admin"}


def _user(request: Request, owner_only: bool = False):
    from northcrest_api.main import current_user

    user = current_user(request)
    if user.role not in OFFICE or (owner_only and user.role not in CONNECTORS):
        raise HTTPException(
            status_code=403,
            detail="Only an owner can connect or disconnect a mailbox." if owner_only else "Email is for owners, dispatchers and the platform admin.",
        )
    return user


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url


def _config(request: Request):
    cfg = gmail_service.config(_base_url(request))
    if cfg is None:
        raise HTTPException(status_code=503, detail="Gmail is not set up for this app yet. See Settings, Setup.")
    if not sealing_ready():
        raise HTTPException(status_code=503, detail="Gmail cannot be connected until CONNECTOR_SECRET is set.")
    return cfg


def sync_in_background(tenant_id: str, account_id: str) -> None:
    """Runs after a response is sent, so a slow mailbox never holds up the screen. Failures are written on the account."""
    try:
        with tenant_connection(_dsn(), tenant_id) as conn:
            mailbox.sync(conn, account_id, "")
    except (GmailError, MailRejected, HTTPException):
        return


@router.get("/gmail/status")
def status(request: Request) -> dict:
    _user(request)
    return {"configured": gmail_service.config(_base_url(request)) is not None and sealing_ready()}


@router.post("/gmail/start")
def start(request: Request) -> dict:
    user = _user(request, owner_only=True)
    cfg = _config(request)
    return {"url": gmail.authorize_url(cfg, sign_state(user.tenant_id, user.user_id, "gmail"))}


@router.get("/gmail/callback")
def callback(request: Request, background: BackgroundTasks, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    web = os.environ.get("WEB_BASE_URL", "").strip().rstrip("/") or _base_url(request)
    trusted = read_state(state)
    if trusted is None or trusted.get("p") != "gmail":
        raise HTTPException(status_code=400, detail="That sign-in link expired. Start the connection again.")
    if error or not code:
        return RedirectResponse(f"{web}/mail?gmail=cancelled", status_code=303)
    cfg = _config(request)
    try:
        tokens = gmail.exchange_code(cfg, code, gmail_service.HTTP())
        address = GmailClient(tokens["access_token"], gmail_service.HTTP()).address()
        if not address:
            raise GmailError("Google did not say which address this is.")
        with tenant_connection(_dsn(), str(trusted["t"])) as conn:
            account_id = gmail_service.connect(conn, str(trusted["u"]), address, tokens)
    except GmailError:
        return RedirectResponse(f"{web}/mail?gmail=failed", status_code=303)
    background.add_task(sync_in_background, str(trusted["t"]), account_id)
    return RedirectResponse(f"{web}/mail?gmail=connected", status_code=303)


@router.post("/accounts/{account_id}/sync")
def sync_now(account_id: str, request: Request) -> dict:
    user = _user(request)
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            added = mailbox.sync(conn, account_id, _base_url(request))
    except GmailError as exc:
        # The reason is saved on the account, so the inbox banner shows it too.
        raise HTTPException(status_code=409 if exc.reconnect else 502, detail=str(exc)) from exc
    except MailRejected as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"added": added}


@router.post("/accounts/{account_id}/disconnect")
def disconnect(account_id: str, request: Request) -> dict:
    user = _user(request, owner_only=True)
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            mailbox.disconnect(conn, account_id)
    except (MailRejected, MailNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"message": "Mailbox disconnected. Mail already in the inbox stays."}
