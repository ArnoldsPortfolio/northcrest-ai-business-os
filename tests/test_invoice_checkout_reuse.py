"""One open Stripe Checkout Session per unpaid invoice. Stripe is faked. Postgres serializes concurrent opens."""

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
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"


class FakeCheckoutStripe:
    def __init__(self) -> None:
        self.sessions: dict[str, dict] = {}
        self.creates = 0
        self.expires: list[str] = []
        self.lock = threading.Lock()
        self.expire_conflict = ""

    def post(self, url, data=None, headers=None, timeout=None):
        path = url.split(".com", 1)[-1]
        if path.endswith("/expire"):
            session_id = path.rsplit("/", 2)[-2]
            return self._expire(session_id)
        return self._create()

    def get(self, url, headers=None, timeout=None):
        session_id = url.rsplit("/", 1)[-1]
        body = self.sessions.get(session_id) or {"id": session_id, "status": "expired"}
        return _response(200, body)

    def _create(self):
        with self.lock:
            self.creates += 1
            session_id = f"cs_reuse_{self.creates}"
            body = {
                "id": session_id,
                "url": f"https://checkout.stripe.test/c/{session_id}",
                "status": "open",
                "payment_status": "unpaid",
                "expires_at": int(time.time()) + 3600,
            }
            self.sessions[session_id] = body
            return _response(200, body)

    def _expire(self, session_id: str):
        with self.lock:
            self.expires.append(session_id)
            current = self.sessions.get(session_id) or {"id": session_id}
            if self.expire_conflict == session_id or current.get("payment_status") == "paid":
                current["status"] = "complete"
                current["payment_status"] = "paid"
                self.sessions[session_id] = current
                return _response(400, {"error": {"message": "already complete"}})
            current["status"] = "expired"
            self.sessions[session_id] = current
            return _response(200, current)

    def mark_paid(self, session_id: str) -> None:
        body = self.sessions[session_id]
        body["status"] = "complete"
        body["payment_status"] = "paid"


def _response(status: int, body: dict):
    class Response:
        status_code = status

        def json(self_inner):
            return dict(body)

    return Response()


@pytest.fixture()
def client() -> TestClient:
    test_client = TestClient(app)
    response = test_client.post("/v1/session/login", json={"email": OWNER, "password": StaffLogin().password_for(OWNER)})
    assert response.status_code == 200, response.text
    return test_client


@pytest.fixture()
def stripe(monkeypatch) -> FakeCheckoutStripe:
    fake = FakeCheckoutStripe()
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", fake.post)
    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.get", fake.get)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.test")
    return fake


@pytest.fixture(autouse=True)
def _clean():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM invoice_checkout_sessions WHERE invoice_id IN (SELECT id FROM invoices WHERE title LIKE 'Reuse test%')")
        conn.execute("DELETE FROM payments WHERE invoice_id IN (SELECT id FROM invoices WHERE title LIKE 'Reuse test%')")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM invoices WHERE title LIKE 'Reuse test%')")
        conn.execute("DELETE FROM invoices WHERE title LIKE 'Reuse test%'")


def _sent(client: TestClient, amount: float = 120) -> dict:
    people = client.get("/v1/billing/sources").json()["contacts"]
    contact = next(c["id"] for c in people if c.get("email"))
    made = client.post("/v1/billing/receivables", json={"contact_id": contact, "title": "Reuse test job", "amount": amount}).json()["invoice"]
    return client.post(f"/v1/billing/receivables/{made['id']}/send", json={"online_payment": True}).json()["invoice"]


def _open(client: TestClient, pay_link: str):
    return client.get(pay_link.replace("https://api.test", ""), follow_redirects=False)


def test_repeated_opens_reuse_one_checkout_session(client: TestClient, stripe: FakeCheckoutStripe) -> None:
    sent = _sent(client)
    first = _open(client, sent["pay_link"])
    second = _open(client, sent["pay_link"])
    assert first.status_code == 303 and second.status_code == 303
    assert first.headers["location"] == second.headers["location"]
    assert stripe.creates == 1
    with psycopg.connect(MIGRATE) as conn:
        rows = conn.execute(
            "SELECT status, stripe_session_id FROM invoice_checkout_sessions WHERE invoice_id = %s",
            (sent["id"],),
        ).fetchall()
    assert len(rows) == 1 and rows[0][0] == "open"


def test_concurrent_opens_create_one_session(client: TestClient, stripe: FakeCheckoutStripe) -> None:
    sent = _sent(client)
    locations: list[str] = []

    def visit() -> None:
        local = TestClient(app)
        response = _open(local, sent["pay_link"])
        locations.append(response.headers.get("location", ""))

    threads = [threading.Thread(target=visit) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert stripe.creates == 1
    assert len(set(locations)) == 1
    assert locations[0].startswith("https://checkout.stripe.test/c/")


def test_a_changed_balance_expires_the_old_session_before_a_new_one(client: TestClient, stripe: FakeCheckoutStripe) -> None:
    sent = _sent(client, 120)
    first = _open(client, sent["pay_link"])
    old_id = first.headers["location"].rsplit("/", 1)[-1]
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("UPDATE invoices SET balance_amount = 40 WHERE id = %s", (sent["id"],))
    second = _open(client, sent["pay_link"])
    assert second.status_code == 303
    assert second.headers["location"] != first.headers["location"]
    assert stripe.creates == 2
    assert old_id in stripe.expires


def test_a_paid_session_is_never_replaced(client: TestClient, stripe: FakeCheckoutStripe) -> None:
    sent = _sent(client)
    first = _open(client, sent["pay_link"])
    session_id = first.headers["location"].rsplit("/", 1)[-1]
    stripe.mark_paid(session_id)
    again = _open(client, sent["pay_link"])
    assert again.status_code == 200
    assert "Thank you" in again.text
    assert stripe.creates == 1


def test_payment_during_expire_does_not_open_a_new_charge(client: TestClient, stripe: FakeCheckoutStripe) -> None:
    sent = _sent(client, 120)
    first = _open(client, sent["pay_link"])
    session_id = first.headers["location"].rsplit("/", 1)[-1]
    stripe.expire_conflict = session_id
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("UPDATE invoices SET balance_amount = 40 WHERE id = %s", (sent["id"],))
    again = _open(client, sent["pay_link"])
    assert again.status_code == 200
    assert "Thank you" in again.text
    assert stripe.creates == 1
