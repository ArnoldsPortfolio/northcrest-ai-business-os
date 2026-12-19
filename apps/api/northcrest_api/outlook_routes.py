"""Connect Outlook to the email dashboard. Owners connect; sync, disconnect and reply are shared with Gmail (see gmail_routes)."""

import os

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import RedirectResponse
from northcrest_adapters import outlook
from northcrest_adapters.outlook import OutlookClient, OutlookError
from northcrest_db.session import tenant_connection

from northcrest_api import mailbox, outlook_service
from northcrest_api.connection_routes import read_state, sign_state
from northcrest_api.gmail_routes import _dsn, _user, sync_in_background
from northcrest_api.intake_routes import _base_url

router = APIRouter(prefix="/v1/mail", tags=["mail"])


@router.get("/outlook/status")
def status(request: Request) -> dict:
    _user(request)
    return {"configured": mailbox.configured("outlook", _base_url(request))}


@router.post("/outlook/start")
def start(request: Request) -> dict:
    user = _user(request, owner_only=True)
    cfg = mailbox.config("outlook", _base_url(request))
    return {"url": outlook.authorize_url(cfg, sign_state(user.tenant_id, user.user_id, "outlook"))}


@router.get("/outlook/callback")
def callback(request: Request, background: BackgroundTasks, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    web = os.environ.get("WEB_BASE_URL", "").strip().rstrip("/") or _base_url(request)
    trusted = read_state(state)
    if trusted is None or trusted.get("p") != "outlook":
        raise HTTPException(status_code=400, detail="That sign-in link expired. Start the connection again.")
    if error or not code:
        return RedirectResponse(f"{web}/mail?outlook=cancelled", status_code=303)
    cfg = mailbox.config("outlook", _base_url(request))
    try:
        tokens = outlook.exchange_code(cfg, code, outlook_service.HTTP())
        address = OutlookClient(tokens["access_token"], outlook_service.HTTP()).address()
        if not address:
            raise OutlookError("Microsoft did not say which address this is.")
        with tenant_connection(_dsn(), str(trusted["t"])) as conn:
            account_id = outlook_service.connect(conn, str(trusted["u"]), address, tokens)
    except OutlookError:
        return RedirectResponse(f"{web}/mail?outlook=failed", status_code=303)
    background.add_task(sync_in_background, str(trusted["t"]), account_id)
    return RedirectResponse(f"{web}/mail?outlook=connected", status_code=303)
