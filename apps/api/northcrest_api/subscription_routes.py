"""Self-serve product subscription. The company comes from the session, never from the body."""

import os

from fastapi import APIRouter, HTTPException, Request
from northcrest_adapters.saas_subscription import SaasSubscription, SubscriptionRejected
from northcrest_adapters.stripe_billing import PlanNotConfigured, ProductSubscriptionBilling
from northcrest_adapters.stripe_pay import StripeConfig, StripeError
from northcrest_core.subscription import PAID_TIERS
from northcrest_db.entitlement_store import PlatformEntitlementStore
from northcrest_db.session import tenant_connection
from northcrest_db.subscription_checkout_store import SubscriptionCheckoutStore
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.intake_routes import _base_url

router = APIRouter(prefix="/v1/subscription", tags=["subscription"])


class CheckoutBody(BaseModel):
    plan_tier: str


@router.get("")
def current(request: Request) -> dict:
    user = _owner(request)
    config = StripeConfig.from_env()
    if config is None:
        return _unconfigured(user.tenant_id)
    return _service(config).view(user.tenant_id)


@router.post("/checkout")
def checkout(body: CheckoutBody, request: Request) -> dict:
    user = _owner(request)
    reject_body_tenant(body.model_dump(), user)
    config = _configured()
    email, name = _profile(user)
    desk = _desk(request)
    try:
        url = _service(config).checkout(
            user.tenant_id,
            body.plan_tier,
            email,
            name,
            f"{desk}/settings/plan?checkout=success",
            f"{desk}/settings/plan?checkout=cancel",
        )
    except PlanNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except SubscriptionRejected as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except StripeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except LookupError:
        raise HTTPException(status_code=404, detail="Not found") from None
    return {"url": url}


@router.post("/portal")
def portal(request: Request) -> dict:
    user = _owner(request)
    config = _configured()
    try:
        url = _service(config).portal(user.tenant_id, f"{_desk(request)}/settings/plan")
    except SubscriptionRejected as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except StripeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"url": url}


def _owner(request: Request):
    from northcrest_api.main import current_user

    user = current_user(request)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can change the company plan.")
    return user


def _configured() -> StripeConfig:
    config = StripeConfig.from_env()
    if config is None:
        raise HTTPException(status_code=503, detail="Stripe is not set up")
    return config


def _service(config: StripeConfig) -> SaasSubscription:
    from northcrest_api.main import settings

    platform = settings().platform_url
    return SaasSubscription(
        PlatformEntitlementStore(platform),
        ProductSubscriptionBilling(config),
        SubscriptionCheckoutStore(platform),
    )


def _unconfigured(tenant_id: str) -> dict:
    from northcrest_api.main import settings

    row = PlatformEntitlementStore(settings().platform_url).for_tenant(tenant_id)
    return {
        "plan_tier": row["plan_tier"],
        "subscription_status": row["subscription_status"],
        "stripe_customer": bool(row["stripe_customer_id"]),
        "can_checkout": False,
        "stripe_configured": False,
        "prices_configured": {tier: False for tier in PAID_TIERS},
    }


def _profile(user) -> tuple[str, str]:
    from northcrest_api.main import settings

    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        row = conn.execute(
            """
            SELECT u.email, t.name
            FROM users u
            JOIN tenants t ON t.id = u.tenant_id
            WHERE u.id = %s::uuid AND u.deleted_at IS NULL
            """,
            (user.user_id,),
        ).fetchone()
    if row is None:
        return "", user.full_name
    return str(row["email"] or ""), str(row["name"] or user.full_name)


def _desk(request: Request) -> str:
    web = os.environ.get("WEB_BASE_URL", "").strip().rstrip("/")
    public = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    return web or public or _base_url(request)
