"""Meta ads on the Marketing screen. Owners connect and choose the account; owners and dispatchers read and sync."""

import os

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import RedirectResponse
from northcrest_adapters import meta_ads
from northcrest_adapters.meta_ads import MetaAdsError
from northcrest_core.sealed import sealing_ready
from northcrest_db.session import tenant_connection
from pydantic import BaseModel, Field

from northcrest_api import meta_ads_service as service
from northcrest_api.connection_routes import read_state, sign_state
from northcrest_api.intake_routes import _base_url
from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/ads/meta", tags=["ads"])

READERS = {"owner", "dispatcher", "platform_admin"}


class ChooseBody(BaseModel):
    account_id: str = Field(default="", max_length=60)
    channel: str = Field(default=service.DEFAULT_CHANNEL, max_length=60)


def _user(request: Request, owner_only: bool = False):
    from northcrest_api.main import current_user

    user = current_user(request)
    if user.role not in READERS or (owner_only and user.role != "owner"):
        raise HTTPException(status_code=403, detail="Only an owner can change Meta ads." if owner_only else "Meta ads is for owners and dispatchers.")
    return user


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url


def _config(request: Request):
    cfg = service.config(_base_url(request))
    if cfg is None:
        raise HTTPException(status_code=503, detail="Meta ads is not set up for this app yet. See Settings, Setup.")
    if not sealing_ready():
        raise HTTPException(status_code=503, detail="Meta ads cannot be connected until CONNECTOR_SECRET is set.")
    return cfg


def sync_in_background(tenant_id: str) -> None:
    """Runs after a response is sent. Failures are written on the connection, so the screen shows them."""
    cfg = service.config("")
    if cfg is None:
        return
    try:
        with tenant_connection(_dsn(), tenant_id) as conn:
            service.sync(conn, cfg)
    except MetaAdsError:
        return


def _problem(exc: MetaAdsError) -> HTTPException:
    return HTTPException(status_code=409 if exc.reconnect else 502, detail=str(exc))


@router.get("/status")
def status(request: Request) -> dict:
    user = _user(request)
    configured = service.config(_base_url(request)) is not None and sealing_ready()
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        return jsonable({"configured": configured, **service.status(conn)})


@router.post("/start")
def start(request: Request) -> dict:
    user = _user(request, owner_only=True)
    cfg = _config(request)
    return {"url": meta_ads.authorize_url(cfg, sign_state(user.tenant_id, user.user_id, "meta_ads"))}


@router.get("/callback")
def callback(request: Request, background: BackgroundTasks, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    web = os.environ.get("WEB_BASE_URL", "").strip().rstrip("/") or _base_url(request)
    trusted = read_state(state)
    if trusted is None or trusted.get("p") != "meta_ads":
        raise HTTPException(status_code=400, detail="That sign-in link expired. Start the connection again.")
    if error or not code:
        return RedirectResponse(f"{web}/marketing?metaads=cancelled", status_code=303)
    cfg = _config(request)
    try:
        tokens = meta_ads.exchange_code(cfg, code, service.HTTP())
        with tenant_connection(_dsn(), str(trusted["t"])) as conn:
            service.connect(conn, str(trusted["u"]), cfg, tokens)
    except MetaAdsError:
        return RedirectResponse(f"{web}/marketing?metaads=failed", status_code=303)
    background.add_task(sync_in_background, str(trusted["t"]))
    return RedirectResponse(f"{web}/marketing?metaads=connected", status_code=303)


@router.post("/account")
def choose(body: ChooseBody, request: Request, background: BackgroundTasks) -> dict:
    user = _user(request, owner_only=True)
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            service.choose(conn, body.account_id, body.channel)
    except MetaAdsError as exc:
        raise _problem(exc) from exc
    background.add_task(sync_in_background, user.tenant_id)
    return {"message": "Saved. Meta results are loading."}


@router.post("/sync")
def sync(request: Request) -> dict:
    user = _user(request)
    cfg = _config(request)
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            days = service.sync(conn, cfg)
    except MetaAdsError as exc:
        raise _problem(exc) from exc
    return {"days": days}


@router.post("/disconnect")
def disconnect(request: Request, forget: bool = False) -> dict:
    user = _user(request, owner_only=True)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        service.disconnect(conn, forget)
    return {"message": "Meta ads disconnected. Results already pulled stay." if not forget else "Meta ads disconnected and its results removed."}


@router.get("/report")
def report(request: Request, background: BackgroundTasks, days: int = 30) -> dict:
    user = _user(request)
    window = days if days in (7, 14, 30, 90) else 30
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        state = service.status(conn)
        result = service.report(conn, min(window, 90))
    if service.is_stale(state):
        background.add_task(sync_in_background, user.tenant_id)
    return jsonable({**result, "connected": state["connected"], "account": state.get("account"), "last_synced_at": state.get("last_synced_at")})
