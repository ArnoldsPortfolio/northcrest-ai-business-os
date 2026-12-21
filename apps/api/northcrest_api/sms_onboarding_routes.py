"""Self-serve texting number onboarding. Tenant comes from the session. The public policy page is unauthenticated."""

import os

import psycopg
from fastapi import APIRouter, Body, HTTPException, Request
from northcrest_adapters.sms_provisioning_factory import compliance_registrar, number_provisioner
from northcrest_core.sms_onboarding import OnboardingRejected, live_provisioning_enabled, public_policy
from northcrest_db.session import tenant_connection
from northcrest_db.sms_onboarding_store import PlatformSmsOnboardingStore, SmsOnboardingStore, resolve_sms_policy
from northcrest_sales.errors import SalesForbidden, SalesNotFound, SalesRejected
from northcrest_sales.sms_onboarding import SmsOnboardingService
from northcrest_workflows.errors import WorkflowForbidden
from northcrest_workflows.service import platform_admin
from psycopg.rows import dict_row
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(tags=["sms-onboarding"])
_STATUSES = frozenset({"submitted", "in_review", "approved", "rejected"})


class OverrideBody(BaseModel):
    registration_status: str
    rejection_reason: str = ""


def _base_url(request: Request | None = None) -> str:
    configured = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    return configured or (str(request.base_url).rstrip("/") if request else "")


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url


def _service(conn, request: Request) -> SmsOnboardingService:
    try:
        numbers = number_provisioner()
        compliance = compliance_registrar()
    except OnboardingRejected as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return SmsOnboardingService(
        SmsOnboardingStore(conn),
        numbers,
        compliance,
        base_url=_base_url(request),
        live_provisioning=live_provisioning_enabled(),
    )


def _guard(call):
    try:
        return call()
    except SalesNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SalesForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SalesRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OnboardingRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _run(request: Request, action) -> dict:
    from northcrest_api.main import current_user

    user = current_user(request)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        service = _service(conn, request)
        result = _guard(lambda: action(user, service))
    return jsonable(result)


@router.get("/v1/settings/texting/onboarding")
def onboarding_state(request: Request) -> dict:
    return _run(request, lambda user, service: service.state(user.role))


@router.get("/v1/settings/texting/numbers/available")
def available_numbers(request: Request, type: str = "local", area_code: str = "") -> dict:
    return _run(request, lambda user, service: service.available(user.role, type, area_code))


@router.post("/v1/settings/texting/onboarding")
def submit_onboarding(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, lambda user, service: service.submit(user.role, body))


@router.post("/v1/settings/texting/onboarding/refresh")
def refresh_onboarding(request: Request) -> dict:
    return _run(request, lambda user, service: service.refresh(user.role))


@router.get("/v1/sms-policy/{slug}")
def public_sms_policy(slug: str) -> dict:
    cleaned = slug.strip().lower()
    if not cleaned or len(cleaned) > 80:
        raise HTTPException(status_code=404, detail="Policy not found")
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        row = resolve_sms_policy(conn, cleaned)
    if row is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return jsonable(public_policy(dict(row)))


@router.get("/v1/platform/sms-onboarding")
def platform_listing(request: Request) -> dict:
    store = _platform_store(request)
    return jsonable({"items": store.listing()})


@router.put("/v1/platform/sms-onboarding/{tenant_id}")
def platform_override(tenant_id: str, body: OverrideBody, request: Request) -> dict:
    store = _platform_store(request)
    if body.registration_status not in _STATUSES:
        raise HTTPException(status_code=400, detail="Unknown registration status")
    target = _uuid(tenant_id)
    row = store.override(target, body.registration_status, body.rejection_reason[:500])
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    return jsonable(row)


def _platform_store(request: Request) -> PlatformSmsOnboardingStore:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    try:
        platform_admin(user.role)
    except WorkflowForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return PlatformSmsOnboardingStore(settings().platform_url)


def _uuid(value: str) -> str:
    from uuid import UUID

    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
