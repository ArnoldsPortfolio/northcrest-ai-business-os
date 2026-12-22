"""One open subscription Checkout Session per company. Stripe is faked. Postgres serializes concurrent opens."""

import os
import threading
import time

import psycopg
import pytest
from fastapi.testclient import TestClient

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


class FakeSubscriptionStripe:
    def __init__(self) -> None:
        self.sessions: dict[str, dict] = {}
        self.creates = 0
        self.expires: list[str] = []
        self.customers = 0
        self.lock = threading.Lock()
        self.expire_conflict = ""

    def post(self, url, data=None, headers=None, timeout=None):
        path = url.split(".com", 1)[-1]
        if path.endswith("/customers"):
            with self.lock:
                self.customers += 1
            return _response(200, {"id": "cus_reuse"})
        if path.endswith("/expire"):
            return self._expire(path.rsplit("/", 2)[-2])
        if path.endswith("/checkout/sessions"):
            return self._create(dict(data or {}))
        raise AssertionError(path)

    def get(self, url, headers=None, timeout=None):
        session_id = url.rsplit("/", 1)[-1]
        return _response(200, self.sessions.get(session_id) or {"id": session_id, "status": "expired"})

    def _create(self, form: dict):
        with self.lock:
            self.creates += 1
            session_id = f"cs_sub_{self.creates}"
            body = {
                "id": session_id,
                "url": f"https://checkout.stripe.test/c/{session_id}",
                "status": "open",
                "payment_status": "unpaid",
                "expires_at": int(time.time()) + 3600,
                "metadata": {"plan_tier": form.get("metadata[plan_tier]", "")},
            }
            self.sessions[session_id] = body
            return _response(200, body)

    def _expire(self, session_id: str):
        with self.lock:
            self.expires.append(session_id)
            current = self.sessions.get(session_id) or {"id": session_id}
            if self.expire_conflict == session_id or current.get("status") == "complete":
                current["status"] = "complete"
                current["payment_status"] = "paid"
                self.sessions[session_id] = current
                return _response(400, {"error": {"message": "already complete"}})
            current["status"] = "expired"
            self.sessions[session_id] = current
            return _response(200, current)


def _response(status: int, body: dict):
    class Response:
        status_code = status

        def json(self_inner):
            return dict(body)

    return Response()


def _login() -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": OWNER, "password": StaffLogin().password_for(OWNER)})
    assert response.status_code == 200, response.text
    return client


def _reset() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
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


@pytest.fixture()
def stripe(monkeypatch) -> FakeSubscriptionStripe:
    fake = FakeSubscriptionStripe()
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", fake.post)
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.get", fake.get)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_saas")
    monkeypatch.setenv("STRIPE_PRICE_TIER_1", "price_tier_1")
    monkeypatch.setenv("STRIPE_PRICE_TIER_2", "price_tier_2")
    monkeypatch.setenv("STRIPE_PRICE_TIER_3", "price_tier_3")
    monkeypatch.setenv("WEB_BASE_URL", "https://desk.test")
    return fake


@pytest.fixture(autouse=True)
def _company():
    _reset()
    yield
    _reset()


def test_repeated_checkouts_reuse_one_session(stripe: FakeSubscriptionStripe) -> None:
    owner = _login()
    first = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_2"})
    second = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_2"})
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["url"] == second.json()["url"]
    assert stripe.creates == 1


def test_concurrent_checkouts_create_one_session(stripe: FakeSubscriptionStripe) -> None:
    urls: list[str] = []

    def start() -> None:
        client = _login()
        response = client.post("/v1/subscription/checkout", json={"plan_tier": "tier_1"})
        urls.append(response.json().get("url", ""))

    threads = [threading.Thread(target=start) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert stripe.creates == 1
    assert len(set(urls)) == 1


def test_a_different_plan_expires_the_open_checkout_and_starts_the_new_one(stripe: FakeSubscriptionStripe) -> None:
    owner = _login()
    first = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_1"})
    old_id = first.json()["url"].rsplit("/", 1)[-1]
    second = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_3"})
    assert second.status_code == 200
    assert second.json()["url"] != first.json()["url"]
    assert stripe.creates == 2
    assert old_id in stripe.expires


def test_a_completed_checkout_is_not_replaced(stripe: FakeSubscriptionStripe) -> None:
    owner = _login()
    first = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_2"})
    session_id = first.json()["url"].rsplit("/", 1)[-1]
    stripe.sessions[session_id]["status"] = "complete"
    stripe.sessions[session_id]["payment_status"] = "paid"
    again = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_2"})
    assert again.status_code == 409
    assert stripe.creates == 1


def test_payment_during_expire_does_not_start_a_second_subscription(stripe: FakeSubscriptionStripe) -> None:
    owner = _login()
    first = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_1"})
    session_id = first.json()["url"].rsplit("/", 1)[-1]
    stripe.expire_conflict = session_id
    again = owner.post("/v1/subscription/checkout", json={"plan_tier": "tier_3"})
    assert again.status_code == 409
    assert stripe.creates == 1
