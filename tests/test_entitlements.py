"""Plan tiers, per-company flag overrides, route guards, and Stripe subscription sync."""

import hashlib
import hmac
import json
import os
import time

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_core.entitlements import Entitlements, PlanCatalog, feature_for_path
from northcrest_core.pilot import PilotLimits
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ.setdefault("PLATFORM_ADMIN_PASSWORD", "ci-platform-admin")
os.environ.setdefault("AUTH_RATE_STORE", "postgres")

from northcrest_api.main import app  # noqa: E402
from northcrest_db.platform_admin import PlatformAdminAccount  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
SUMMIT = "jordan.hale@summitpeak.example"
RED = "taylor.ortiz@redmesa.example"
SECRET = "whsec_entitle"
PASSWORD = "pinecrest-owner-1"
SIGNUP = {
    "email": "casey.rivera@pinecrest.example.test",
    "password": PASSWORD,
    "full_name": "Casey Rivera",
    "company_name": "Pinecrest Heating",
}
OTHER = {
    "email": "morgan.ellis@lakeside.example.test",
    "password": "lakeside-owner-1",
    "full_name": "Morgan Ellis",
    "company_name": "Lakeside Plumbing",
}


def _login(email: str) -> TestClient:
    client = TestClient(app)
    password = StaffLogin().password_for(email)
    assert client.post("/v1/session/login", json={"email": email, "password": password}).status_code == 200
    return client


def _wipe_signups() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM auth_rate_windows")
        tables = [r[0] for r in conn.execute("SELECT table_name FROM information_schema.columns WHERE column_name = 'tenant_id' AND table_schema = 'public'")]
        slugs = conn.execute("SELECT id FROM tenants WHERE slug LIKE 'pinecrest-heating%' OR slug LIKE 'lakeside-plumbing%'").fetchall()
        for (tenant,) in slugs:
            conn.execute("SELECT set_config('app.tenant_id', %s, false)", (str(tenant),))
            for _ in range(3):
                for table in tables:
                    try:
                        conn.execute(f'DELETE FROM "{table}" WHERE tenant_id = %s', (tenant,))
                    except psycopg.errors.ForeignKeyViolation:
                        pass
            conn.execute("DELETE FROM tenant_entitlements WHERE tenant_id = %s", (tenant,))
            conn.execute("DELETE FROM tenants WHERE id = %s", (tenant,))


def _tenant(email: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        return str(conn.execute("SELECT tenant_id FROM users WHERE email = %s", (email,)).fetchone()["tenant_id"])


def _signed(event: dict) -> tuple[bytes, dict]:
    body = json.dumps(event).encode()
    stamp = str(int(time.time()))
    sig = hmac.new(SECRET.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={stamp},v1={sig}", "Content-Type": "application/json"}


def _subscription(kind: str, tenant_id: str, price: str, status: str = "active", customer: str = "cus_1") -> dict:
    return {
        "type": kind,
        "data": {
            "object": {
                "id": "sub_1",
                "customer": customer,
                "status": status,
                "metadata": {"tenant_id": tenant_id},
                "items": {"data": [{"price": {"id": price}}]},
            }
        },
    }


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("STRIPE_PRICE_TIER_1", "price_tier_1")
    monkeypatch.setenv("STRIPE_PRICE_TIER_2", "price_tier_2")
    monkeypatch.setenv("STRIPE_PRICE_TIER_3", "price_tier_3")
    _wipe_signups()
    yield
    _wipe_signups()
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM tenant_quotas")
        conn.execute(
            """
            UPDATE tenant_entitlements SET plan_tier = 'tier_3', feature_overrides = '{}'::jsonb,
              stripe_customer_id = NULL, stripe_subscription_id = NULL, subscription_status = 'none'
            WHERE tenant_id IN (SELECT tenant_id FROM users WHERE email IN (%s, %s))
            """,
            (SUMMIT, RED),
        )


def test_plan_catalog_defaults_and_pilot_honors_env(monkeypatch) -> None:
    catalog = PlanCatalog()
    pilot = catalog.plan("pilot").features
    assert pilot["assistant"] and pilot["finance"] and not pilot["marketing"] and not pilot["agents"]
    assert catalog.plan("tier_1").features["finance"] and not catalog.plan("tier_1").features["marketing"]
    assert catalog.plan("tier_2").features["marketing"] and catalog.plan("tier_2").features["teammates"]
    assert catalog.plan("tier_3").features["agents"] and not catalog.plan("tier_3").features["prototype_features"]
    monkeypatch.setenv("PILOT_DAILY_TOKEN_LIMIT", "42")
    assert PilotLimits(plan_tier="pilot").daily_tokens() == 42
    assert PilotLimits(plan_tier="tier_1").daily_tokens() == 250_000
    assert PilotLimits(plan_tier="tier_3").monthly_tokens() == 20_000_000
    assert PilotLimits(plan_tier="tier_3").monthly_sms() == 1_500
    assert PilotLimits(plan_tier="tier_3").monthly_email() == 5_000
    assert PilotLimits(plan_tier="tier_3").monthly_voice() == 1_000
    assert PilotLimits(plan_tier="tier_3").daily_tokens() == 1_000_000
    assert PilotLimits({"daily_token_limit": 0}, "tier_1").daily_tokens() == 0
    assert PilotLimits({"monthly_voice_minute_limit": 0}, "tier_3").monthly_voice() == 0
    assert Entitlements("pilot", {"marketing": True}).allows("marketing")
    assert not Entitlements("tier_3", {"agents": False}).allows("agents")
    assert feature_for_path("/v1/marketing/campaigns") == "marketing"
    assert feature_for_path("/v1/sales/customers") == "customers"


def test_new_signup_starts_on_pilot_and_marketing_is_forbidden() -> None:
    client = TestClient(app)
    assert client.post("/v1/auth/signup", json=SIGNUP).status_code == 200
    me = client.get("/v1/me").json()
    assert me["plan_tier"] == "pilot"
    assert me["features"]["assistant"] is True
    assert me["features"]["marketing"] is False
    blocked = client.get("/v1/marketing")
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "This feature is not included in your plan."
    assert client.get("/v1/feedback").status_code == 200


def test_override_beats_the_plan_and_stays_inside_the_company() -> None:
    first = TestClient(app)
    second = TestClient(app)
    assert first.post("/v1/auth/signup", json=SIGNUP).status_code == 200
    assert second.post("/v1/auth/signup", json=OTHER).status_code == 200
    admin = _login(PlatformAdminAccount.EMAIL)
    pine = first.get("/v1/me").json()["tenant_id"]
    saved = admin.put(
        f"/v1/platform/quotas/{pine}",
        json={"plan_tier": "pilot", "feature_overrides": {"marketing": True}, "daily_token_limit": None},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["features"]["marketing"] is True
    assert first.get("/v1/marketing").status_code == 200
    assert second.get("/v1/marketing").status_code == 403
    assert second.get("/v1/me").json()["features"]["marketing"] is False


def test_stripe_subscription_upgrades_and_cancel_returns_to_pilot() -> None:
    client = TestClient(app)
    assert client.post("/v1/auth/signup", json=SIGNUP).status_code == 200
    tenant = client.get("/v1/me").json()["tenant_id"]
    hook = TestClient(app)
    body, headers = _signed(_subscription("customer.subscription.created", tenant, "price_tier_2"))
    created = hook.post("/v1/webhooks/stripe", content=body, headers=headers)
    assert created.status_code == 200, created.text
    assert created.json()["result"] == "tier_2"
    assert client.get("/v1/me").json()["plan_tier"] == "tier_2"
    assert client.get("/v1/marketing").status_code == 200
    body, headers = _signed(_subscription("customer.subscription.updated", tenant, "price_tier_3"))
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "tier_3"
    body, headers = _signed(_subscription("customer.subscription.deleted", tenant, "price_tier_3", status="canceled"))
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "pilot"
    me = client.get("/v1/me").json()
    assert me["plan_tier"] == "pilot"
    assert client.get("/v1/marketing").status_code == 403


def test_stripe_subscription_looks_up_the_company_by_customer_id() -> None:
    client = TestClient(app)
    assert client.post("/v1/auth/signup", json=SIGNUP).status_code == 200
    tenant = client.get("/v1/me").json()["tenant_id"]
    hook = TestClient(app)
    body, headers = _signed(_subscription("customer.subscription.created", tenant, "price_tier_1", customer="cus_pine"))
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "tier_1"
    event = _subscription("customer.subscription.updated", "", "price_tier_2", customer="cus_pine")
    event["data"]["object"]["metadata"] = {}
    body, headers = _signed(event)
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "tier_2"
    assert client.get("/v1/me").json()["plan_tier"] == "tier_2"


def test_only_platform_admin_can_change_a_plan() -> None:
    owner = _login(SUMMIT)
    assert owner.put(f"/v1/platform/quotas/{_tenant(SUMMIT)}", json={"plan_tier": "pilot"}).status_code == 403
    admin = _login(PlatformAdminAccount.EMAIL)
    listed = admin.get("/v1/platform/quotas")
    assert listed.status_code == 200
    row = next(item for item in listed.json()["companies"] if item["slug"] == "summit-peak")
    assert row["plan_tier"] == "tier_3"
    saved = admin.put(f"/v1/platform/quotas/{row['tenant_id']}", json={"plan_tier": "tier_1", "feature_overrides": {"agents": True}})
    assert saved.status_code == 200, saved.text
    assert saved.json()["plan_tier"] == "tier_1"
    assert saved.json()["features"]["agents"] is True
    assert saved.json()["effective"]["daily_token_limit"] == 250_000
    assert row["effective"]["monthly_voice_minute_limit"] == 1_000
    assert row["effective"]["monthly_sms_limit"] == 1_500
    assert row["effective"]["monthly_token_limit"] == 20_000_000
