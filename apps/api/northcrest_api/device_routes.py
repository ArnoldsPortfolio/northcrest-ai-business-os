"""Phones that receive push notifications. Registering a phone is what opts it in; signing out removes it."""

from fastapi import APIRouter, Body, HTTPException, Request
from northcrest_adapters.apns import ApnsPush, MockPush
from northcrest_db.device_store import DeviceStore
from northcrest_db.session import tenant_connection
from northcrest_team.push import PushRejected, PushService

router = APIRouter(tags=["devices"])
_MOCK = MockPush()


def push_provider():
    return ApnsPush.from_env() or _MOCK


def push_service(conn) -> PushService:
    return PushService(DeviceStore(conn), push_provider())


def _run(request: Request, action) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        try:
            return action(user, push_service(conn))
        except PushRejected as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/v1/devices/status")
def status(request: Request) -> dict:
    return _run(request, lambda user, push: push.status(user.user_id))


@router.post("/v1/devices")
def register(request: Request, body: dict = Body(...)) -> dict:
    def go(user, push):
        push.register(user.user_id, str(body.get("platform") or "ios"), str(body.get("token") or ""))
        return push.status(user.user_id)

    return _run(request, go)


@router.post("/v1/devices/remove")
def remove(request: Request, body: dict = Body(...)) -> dict:
    def go(user, push):
        push.remove(user.user_id, str(body.get("token") or ""))
        return push.status(user.user_id)

    return _run(request, go)


@router.post("/v1/devices/test")
def test(request: Request) -> dict:
    return _run(request, lambda user, push: push.test(user.user_id))
