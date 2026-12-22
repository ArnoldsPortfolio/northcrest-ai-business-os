"""Stripe webhook crash recovery: processing is not done, and a retry can finish the payment."""

import hashlib
import hmac
import json
import os
import threading
import time

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.stripe_event_log import StripeEventLog

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
PLATFORM = os.environ["DATABASE_URL_PLATFORM"]
OWNER = "jordan.hale@summitpeak.example"
SECRET = "whsec_recover"


@pytest.fixture()
def client() -> TestClient:
    test_client = TestClient(app)
    response = test_client.post("/v1/session/login", json={"email": OWNER, "password": StaffLogin().password_for(OWNER)})
    assert response.status_code == 200, response.text
    return test_client


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.test")
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM stripe_events WHERE event_id LIKE 'evt_recover%'")
        conn.execute("DELETE FROM payments WHERE invoice_id IN (SELECT id FROM invoices WHERE title LIKE 'Recover test%')")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM invoices WHERE title LIKE 'Recover test%')")
        conn.execute("DELETE FROM invoices WHERE title LIKE 'Recover test%'")


def _sent_invoice(client: TestClient) -> dict:
    people = client.get("/v1/billing/sources").json()["contacts"]
    contact = next(c["id"] for c in people if c.get("email"))
    made = client.post("/v1/billing/receivables", json={"contact_id": contact, "title": "Recover test job", "amount": 80}).json()["invoice"]
    return client.post(f"/v1/billing/receivables/{made['id']}/send", json={"online_payment": True}).json()["invoice"]


def _tenant_of(invoice_id: str) -> str:
    with psycopg.connect(MIGRATE) as conn:
        return str(conn.execute("SELECT tenant_id FROM invoices WHERE id = %s", (invoice_id,)).fetchone()[0])


def _signed(event: dict) -> tuple[bytes, dict]:
    body = json.dumps(event).encode()
    stamp = str(int(time.time()))
    sig = hmac.new(SECRET.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={stamp},v1={sig}", "Content-Type": "application/json"}


def _event(tenant: str, invoice: str, event_id: str) -> dict:
    return {
        "id": event_id,
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_recover",
                "payment_intent": "pi_recover",
                "payment_status": "paid",
                "amount_total": 8000,
                "metadata": {"tenant_id": tenant, "invoice_id": invoice},
            }
        },
    }


def test_a_crash_after_claim_does_not_drop_the_payment(client: TestClient) -> None:
    sent = _sent_invoice(client)
    event = _event(_tenant_of(sent["id"]), sent["id"], "evt_recover_crash")
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO stripe_events (event_id, event_type, result, status, claimed_at)
            VALUES ('evt_recover_crash', 'checkout.session.completed', '', 'processing', now() - interval '2 minutes')
            """
        )
    body, headers = _signed(event)
    response = client.post("/v1/webhooks/stripe", content=body, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["result"] == "recorded"
    row = client.get(f"/v1/billing/receivables/{sent['id']}").json()
    assert row["state"] == "paid" and row["balance"] == 0
    again = client.post("/v1/webhooks/stripe", content=body, headers=headers).json()
    assert again["result"] == "duplicate"


def test_an_in_flight_event_is_not_acked_as_done(client: TestClient) -> None:
    sent = _sent_invoice(client)
    event = _event(_tenant_of(sent["id"]), sent["id"], "evt_recover_busy")
    logbook = StripeEventLog(PLATFORM)
    claimed = logbook.claim("evt_recover_busy", "checkout.session.completed")
    assert claimed.owned
    body, headers = _signed(event)
    busy = client.post("/v1/webhooks/stripe", content=body, headers=headers)
    assert busy.status_code == 409
    assert client.get(f"/v1/billing/receivables/{sent['id']}").json()["balance"] == 80
    logbook.release("evt_recover_busy", claimed.token)
    done = client.post("/v1/webhooks/stripe", content=body, headers=headers)
    assert done.status_code == 200 and done.json()["result"] == "recorded"


def test_two_workers_cannot_claim_the_same_event() -> None:
    logbook = StripeEventLog(PLATFORM)
    seen: list[str] = []

    def worker() -> None:
        seen.append(logbook.claim("evt_recover_race", "checkout.session.completed").state)

    first = threading.Thread(target=worker)
    second = threading.Thread(target=worker)
    first.start()
    second.start()
    first.join()
    second.join()
    assert seen.count("claimed") == 1
    assert seen.count("busy") == 1


def test_legacy_empty_result_rows_are_retryable_and_finished_rows_stay_done() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO stripe_events (event_id, event_type, result, status, claimed_at, finished_at)
            VALUES
              ('evt_recover_legacy_done', 'checkout.session.completed', 'recorded', 'done', now(), now()),
              ('evt_recover_legacy_open', 'checkout.session.completed', '', 'failed', now(), NULL)
            """
        )
    logbook = StripeEventLog(PLATFORM)
    assert logbook.claim("evt_recover_legacy_done", "checkout.session.completed").state == "done"
    retry = logbook.claim("evt_recover_legacy_open", "checkout.session.completed")
    assert retry.owned
    logbook.finish("evt_recover_legacy_open", "recorded", retry.token)
    assert logbook.claim("evt_recover_legacy_open", "checkout.session.completed").state == "done"
