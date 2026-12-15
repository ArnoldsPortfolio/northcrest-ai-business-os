"""Client first-run. Tenant id comes from the session cookie only."""

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.session import tenant_connection
from northcrest_onboarding.errors import OnboardingForbidden, OnboardingRejected
from northcrest_onboarding.service import OnboardingService
from northcrest_onboarding.store import OnboardingStore
from northcrest_tenancy.binding import reject_body_tenant
from northcrest_workflows.errors import WorkflowRejected
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/onboarding", tags=["onboarding"])


class ProfileBody(BaseModel):
    business_name: str = ""
    city: str = ""
    trade: str = ""
    tenant_id: str | None = None


class ChoiceBody(BaseModel):
    offer_id: str = ""
    tenant_id: str | None = None


@router.get("")
def read_setup(request: Request) -> dict:
    return _call(request, None, lambda service, _user: service.read())


@router.get("/guide")
def read_guide(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.guide(user.role))


@router.put("/profile")
def save_profile(body: ProfileBody, request: Request) -> dict:
    payload = body.model_dump()
    return _call(request, payload, lambda service, _user: service.save_profile(_user.role, body.business_name, body.city, body.trade))


@router.put("/choice")
def save_choice(body: ChoiceBody, request: Request) -> dict:
    payload = body.model_dump()
    return _call(request, payload, lambda service, _user: service.save_choice(_user.role, body.offer_id))


@router.post("/finish")
def finish(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.finish(user.role, user.user_id))


@router.post("/skip")
def skip(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.skip(user.role))


@router.post("/reopen")
def reopen(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.reopen(user.role))


def _call(request: Request, body: dict | None, action) -> dict:
    user, dsn = _session(request)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(dsn, user.tenant_id) as conn:
            result = action(OnboardingService(OnboardingStore(conn), conn), user)
    except OnboardingForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except OnboardingRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkflowRejected as exc:
        raise HTTPException(status_code=400, detail="We couldn't add that to your board.") from exc
    return jsonable(result)


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    return current_user(request), settings().database_url
