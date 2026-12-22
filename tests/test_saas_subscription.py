"""Product subscription checkout, billing portal, and lifecycle webhooks. Stripe itself is faked."""

import hashlib
import hmac
import json
import os
import time

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters.saas_subscription import SaasSubscription, SubscriptionRejected
from northcrest_adapters.stripe_billing import PlanNotConfigured, ProductSubscriptionBilling, StripeFormClient
from northcrest_adapters.stripe_pay import StripeConfig, subscription_checkout, subscription_payment_failed
from northcrest_core.subscription import decide

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
SECRET = "whsec_saas"
OTHER = "00000000-0000-0000-0000-000000000099"


class FakeStripe:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.keys: list[str] = []

    def post(self, path: str, form: dict[str, str], idempotency_key: str = "") -> dict:
        self.calls.append((path, dict(form)))
        self.keys.append(idempotency_key)
        if path == "/v1/customers":
            return {"id": "cus_made"}
        if path == "/v1/checkout/sessions":
            return {"id": "cs_1", "url": "https://checkout.stripe.test/c/pay", "status": "open"}
        if path.endswith("/expire"):
            return {"id": path.split("/")[-2], "status": "expired"}
        if path == "/v1/billing_portal/sessions":
            return {"id": "bps_1", "url": "https://billing.stripe.test/p/session"}
        raise AssertionError(path)

    def get(self, path: str) -> dict:
        return {"id": path.rsplit("/", 1)[-1], "status": "open", "url": "https://checkout.stripe.test/c/pay"}


class MemoryStore:
    def __init__(self) -> None:
        self.row = {
            "plan_tier": "pilot",
            "feature_overrides": {},
            "stripe_customer_id": None,
            "stripe_subscription_id": None,
            "subscription_status": "none",
        }

    def for_tenant(self, tenant_id: str) -> dict:
        return dict(self.row)

    def remember_customer(self, tenant_id: str, customer_id: str) -> str:
        if not self.row["stripe_customer_id"]:
            self.row["stripe_customer_id"] = customer_id
        return str(self.row["stripe_customer_id"])


def test_checkout_reuses_a_customer_and_portal_needs_one() -> None:
    stripe = FakeStripe()
    billing = ProductSubscriptionBilling(StripeConfig("sk_test_x", "whsec"), stripe)
    store = MemoryStore()
    service = SaasSubscription(store, billing)
    with pytest.raises(SubscriptionRejected, match="Start a plan"):
        service.portal("tenant-a", "https://desk.test/settings/plan")
    url = service.checkout("tenant-a", "tier_2", "owner@example.test", "Pine Heating", "https://desk.test/ok", "https://desk.test/cancel")
    assert url == "https://checkout.stripe.test/c/pay"
    assert store.row["stripe_customer_id"] == "cus_made"
    customer, session = stripe.calls
    assert customer[0] == "/v1/customers"
    assert customer[1]["metadata[tenant_id]"] == "tenant-a"
    assert session[1]["mode"] == "subscription"
    assert session[1]["customer"] == "cus_made"
    assert session[1]["line_items[0][price]"] == "price_tier_2"
    assert session[1]["metadata[tenant_id]"] == "tenant-a"
    assert session[1]["metadata[plan_tier]"] == "tier_2"
    assert session[1]["subscription_data[metadata][tenant_id]"] == "tenant-a"
    assert session[1]["client_reference_id"] == "tenant-a"
    again = service.checkout("tenant-a", "tier_1", "owner@example.test", "Pine Heating", "https://desk.test/ok", "https://desk.test/cancel")
    assert again.startswith("https://checkout.stripe.test/")
    assert [call[0] for call in stripe.calls].count("/v1/customers") == 1
    portal = service.portal("tenant-a", "https://desk.test/settings/plan")
    assert portal == "https://billing.stripe.test/p/session"
    assert stripe.calls[-1][1]["customer"] == "cus_made"


def test_a_live_subscription_is_not_checked_out_again() -> None:
    stripe = FakeStripe()
    billing = ProductSubscriptionBilling(StripeConfig("sk_test_x", "whsec"), stripe)
    store = MemoryStore()
    store.row["subscription_status"] = "active"
    store.row["stripe_customer_id"] = "cus_live"
    service = SaasSubscription(store, billing)
    with pytest.raises(SubscriptionRejected, match="already has a subscription"):
        service.checkout("tenant-a", "tier_3", "", "", "https://desk.test/ok", "https://desk.test/cancel")
    assert stripe.calls == []


def test_a_missing_price_is_refused_before_a_customer_is_created(monkeypatch) -> None:
    monkeypatch.delenv("STRIPE_PRICE_TIER_1", raising=False)
    stripe = FakeStripe()
    billing = ProductSubscriptionBilling(StripeConfig("sk_test_x", "whsec"), stripe)
    with pytest.raises(PlanNotConfigured):
        SaasSubscription(MemoryStore(), billing).checkout("tenant-a", "tier_1", "", "", "https://ok", "https://cancel")
    assert stripe.calls == []


def test_stripe_form_client_refuses_a_non_page(monkeypatch) -> None:
    def fake_post(url, data=None, headers=None, timeout=None):
        assert headers["Authorization"] == "Bearer sk_test_x"
        assert headers["Idempotency-Key"]
        assert "sk_test_x" not in json.dumps(data)

        class Response:
            status_code = 200

            def json(self):
                return {"id": "cs_1"}

        return Response()

    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", fake_post)
    billing = ProductSubscriptionBilling(StripeConfig("sk_test_x", "whsec"), StripeFormClient("sk_test_x"))
    with pytest.raises(Exception, match="checkout page"):
        billing.checkout_url(tier="tier_1", tenant_id="t", customer_id="cus_1", success_url="https://ok", cancel_url="https://cancel")


def test_subscription_events_choose_tier_status_and_ignore_a_stale_subscription() -> None:
    current = {"plan_tier": "tier_3", "subscription_status": "active", "stripe_subscription_id": "sub_new", "stripe_customer_id": "cus_1"}
    failed = decide(current, {"past_due": True, "subscription_id": "sub_new", "customer_id": "cus_1", "status": "past_due"}, "tier_3")
    assert failed.result == "past_due" and failed.plan_tier == "tier_3" and failed.status == "past_due"
    stale = decide(
        current,
        {"ended": True, "subscription_id": "sub_old", "customer_id": "cus_1", "status": "canceled"},
        None,
    )
    assert stale.result == "ignored" and stale.write is False
    canceled = decide(current, {"ended": True, "subscription_id": "sub_new", "status": "canceled", "customer_id": "cus_1"}, None)
    assert canceled.result == "pilot" and canceled.clear_subscription and canceled.plan_tier == "pilot"
    held = decide({"plan_tier": "pilot", "subscription_status": "none", "stripe_subscription_id": None}, {"hold": True, "subscription_id": "sub_1"}, None)
    assert held.result == "incomplete" and held.plan_tier == "pilot"
    upgrade = decide(
        {"plan_tier": "pilot", "subscription_status": "incomplete", "stripe_subscription_id": "sub_old"},
        {"live": True, "subscription_id": "sub_new", "status": "active", "customer_id": "cus_1"},
        "tier_2",
    )
    assert upgrade.result == "tier_2" and upgrade.subscription_id == "sub_new"


def test_parsers_tell_subscription_checkout_from_invoice_payments() -> None:
    paid = {
        "type": "checkout.session.completed",
        "data": {"object": {"mode": "payment", "payment_status": "paid", "metadata": {"invoice_id": "inv", "tenant_id": "t"}}},
    }
    assert subscription_checkout(paid) is None
    session = subscription_checkout(
        {
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "mode": "subscription",
                    "status": "complete",
                    "payment_status": "paid",
                    "customer": "cus_1",
                    "subscription": "sub_1",
                    "metadata": {"tenant_id": "t", "plan_tier": "tier_1"},
                }
            },
        }
    )
    assert session is not None and session["live"] and session["plan_tier"] == "tier_1" and session["tenant_id"] == "t"
    assert subscription_payment_failed({"type": "invoice.payment_failed", "data": {"object": {"customer": "cus_1"}}}) is None
    failed = subscription_payment_failed(
        {"type": "invoice.payment_failed", "data": {"object": {"customer": "cus_1", "subscription": "sub_1", "metadata": {"tenant_id": "t"}}}}
    )
    assert failed is not None and failed["past_due"] and failed["subscription_id"] == "sub_1"


def _login(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def _tenant() -> str:
    with psycopg.connect(MIGRATE) as conn:
        return str(conn.execute("SELECT tenant_id FROM users WHERE email = %s", (OWNER,)).fetchone()[0])


def _reset() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM stripe_events")
        conn.execute("DELETE FROM subscription_checkout_sessions")
        conn.execute(
            """
            UPDATE tenant_entitlements
            SET plan_tier = 'tier_3', feature_overrides = '{}'::jsonb,
                stripe_customer_id = NULL, stripe_subscription_id = NULL, subscription_status = 'none'
            WHERE tenant_id = (SELECT tenant_id FROM users WHERE email = %s)
            """,
            (OWNER,),
        )


def _signed(event: dict) -> tuple[bytes, dict]:
    body = json.dumps(event).encode()
    stamp = str(int(time.time()))
    sig = hmac.new(SECRET.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={stamp},v1={sig}", "Content-Type": "application/json"}


@pytest.fixture(autouse=True)
def _prices(monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("STRIPE_PRICE_TIER_1", "price_tier_1")
    monkeypatch.setenv("STRIPE_PRICE_TIER_2", "price_tier_2")
    monkeypatch.setenv("STRIPE_PRICE_TIER_3", "price_tier_3")
    monkeypatch.setenv("WEB_BASE_URL", "https://desk.test")


@pytest.fixture()
def _company():
    _reset()
    yield
    _reset()


def test_only_the_owner_can_open_checkout_for_the_session_company(monkeypatch, _company) -> None:
    calls: list[tuple[str, dict]] = []

    def fake_post(url, data=None, headers=None, timeout=None):
        assert headers["Authorization"] == "Bearer sk_test_x"
        assert headers["Idempotency-Key"]
        calls.append((url, dict(data)))

        class Response:
            status_code = 200

            def json(self):
                if url.endswith("/customers"):
                    return {"id": "cus_summit"}
                if url.endswith("/billing_portal/sessions"):
                    return {"url": "https://billing.stripe.test/p/1"}
                return {"url": "https://checkout.stripe.test/c/1"}

        return Response()

    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", fake_post)
    owner = _login(OWNER)
    dispatcher = _login(DISPATCHER)
    assert dispatcher.get("/v1/subscription").status_code == 403
    assert dispatcher.post("/v1/subscription/checkout", json={"plan_tier": "tier_1"}).status_code == 403
    stranger = TestClient(app)
    assert stranger.get("/v1/subscription").status_code == 401
    view = owner.get("/v1/subscription")
    assert view.status_code == 200, view.text
    assert view.json()["can_checkout"] is True
    assert view.json()["prices_configured"]["tier_2"] is True
    opened = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_2", "tenant_id": OTHER})
    assert opened.status_code == 200, opened.text
    assert opened.json()["url"] == "https://checkout.stripe.test/c/1"
    form = calls[-1][1]
    assert form["metadata[tenant_id]"] == _tenant()
    assert form["metadata[tenant_id]"] != OTHER
    assert form["metadata[plan_tier]"] == "tier_2"
    assert form["success_url"] == "https://desk.test/settings/plan?checkout=success"
    portal = owner.post("/v1/subscription/portal")
    assert portal.status_code == 200
    assert portal.json()["url"] == "https://billing.stripe.test/p/1"
    assert calls[-1][1]["customer"] == "cus_summit"
    blocked = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_nope"})
    assert blocked.status_code == 400


def test_webhook_sets_the_plan_once_and_payment_failure_keeps_it(_company) -> None:
    owner = _login(OWNER)
    tenant = owner.get("/v1/me").json()["tenant_id"]
    hook = TestClient(app)
    event = {
        "id": "evt_checkout_1",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_sub",
                "mode": "subscription",
                "status": "complete",
                "payment_status": "paid",
                "customer": "cus_summit",
                "subscription": "sub_summit",
                "metadata": {"tenant_id": tenant, "plan_tier": "tier_2"},
            }
        },
    }
    body, headers = _signed(event)
    first = hook.post("/v1/webhooks/stripe", content=body, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["result"] == "tier_2"
    again = hook.post("/v1/webhooks/stripe", content=body, headers=headers)
    assert again.json()["result"] == "duplicate"
    assert owner.get("/v1/subscription").json()["plan_tier"] == "tier_2"
    assert owner.get("/v1/subscription").json()["subscription_status"] == "active"
    assert owner.get("/v1/me").json()["plan_tier"] == "tier_2"
    failed = {
        "id": "evt_fail_1",
        "type": "invoice.payment_failed",
        "data": {"object": {"customer": "cus_summit", "subscription": "sub_summit", "metadata": {"tenant_id": tenant}}},
    }
    body, headers = _signed(failed)
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "past_due"
    view = owner.get("/v1/subscription").json()
    assert view["plan_tier"] == "tier_2" and view["subscription_status"] == "past_due" and view["can_checkout"] is False
    stale = {
        "id": "evt_old_delete",
        "type": "customer.subscription.deleted",
        "data": {"object": {"id": "sub_old", "customer": "cus_summit", "status": "canceled", "metadata": {"tenant_id": tenant}}},
    }
    body, headers = _signed(stale)
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "ignored"
    assert owner.get("/v1/me").json()["plan_tier"] == "tier_2"
    deleted = {
        "id": "evt_delete_1",
        "type": "customer.subscription.deleted",
        "data": {
            "object": {
                "id": "sub_summit",
                "customer": "cus_summit",
                "status": "canceled",
                "metadata": {"tenant_id": tenant},
                "items": {"data": [{"price": {"id": "price_tier_2"}}]},
            }
        },
    }
    body, headers = _signed(deleted)
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "pilot"
    assert owner.get("/v1/me").json()["plan_tier"] == "pilot"
    assert owner.get("/v1/subscription").json()["subscription_status"] == "canceled"
    noise = {"id": "evt_invoice_only", "type": "invoice.payment_failed", "data": {"object": {"customer": "cus_other"}}}
    body, headers = _signed(noise)
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json() == {"ok": True}
    bad, headers = _signed(
        deleted,
    )
    headers["Stripe-Signature"] = "t=1,v1=dead"
    assert hook.post("/v1/webhooks/stripe", content=bad, headers=headers).status_code == 400


def test_portal_and_unconfigured_prices_are_refused(_company, monkeypatch) -> None:
    owner = _login(OWNER)
    assert owner.post("/v1/subscription/portal").status_code == 409
    monkeypatch.delenv("STRIPE_PRICE_TIER_3")
    missing = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_3"})
    assert missing.status_code == 503
    monkeypatch.delenv("STRIPE_SECRET_KEY")
    assert owner.get("/v1/subscription").json()["stripe_configured"] is False
    assert owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_1"}).status_code == 503


def test_subscription_updated_changes_tier_and_incomplete_does_not(_company) -> None:
    owner = _login(OWNER)
    tenant = _tenant()
    hook = TestClient(app)
    created = {
        "id": "evt_created",
        "type": "customer.subscription.created",
        "data": {
            "object": {
                "id": "sub_summit",
                "customer": "cus_summit",
                "status": "incomplete",
                "metadata": {"tenant_id": tenant},
                "items": {"data": [{"price": {"id": "price_tier_1"}}]},
            }
        },
    }
    body, headers = _signed(created)
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "incomplete"
    assert owner.get("/v1/me").json()["plan_tier"] == "tier_3"
    updated = {
        "id": "evt_updated",
        "type": "customer.subscription.updated",
        "data": {
            "object": {
                "id": "sub_summit",
                "customer": "cus_summit",
                "status": "active",
                "metadata": {"tenant_id": tenant},
                "items": {"data": [{"price": {"id": "price_tier_3"}}]},
            }
        },
    }
    body, headers = _signed(updated)
    assert hook.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "tier_3"
    assert owner.get("/v1/subscription").json()["subscription_status"] == "active"
