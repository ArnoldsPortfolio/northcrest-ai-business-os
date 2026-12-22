import hashlib
import hmac
import json
import os
import time

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_adapters import stripe_pay  # noqa: E402
from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
SECRET = "whsec_test"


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
        conn.execute("DELETE FROM invoice_checkout_sessions WHERE invoice_id IN (SELECT id FROM invoices WHERE title LIKE 'Pay test%')")
        conn.execute("DELETE FROM payments WHERE invoice_id IN (SELECT id FROM invoices WHERE title LIKE 'Pay test%')")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM invoices WHERE title LIKE 'Pay test%')")
        conn.execute("DELETE FROM invoices WHERE title LIKE 'Pay test%'")


def _sent_invoice(client: TestClient, amount: float = 300) -> dict:
    people = client.get("/v1/billing/sources").json()["contacts"]
    contact = next(c["id"] for c in people if c.get("email"))
    made = client.post("/v1/billing/receivables", json={"contact_id": contact, "title": "Pay test job", "amount": amount}).json()["invoice"]
    return client.post(f"/v1/billing/receivables/{made['id']}/send", json={"online_payment": True}).json()["invoice"]


def _tenant_of(invoice_id: str) -> str:
    with psycopg.connect(MIGRATE) as conn:
        return str(conn.execute("SELECT tenant_id FROM invoices WHERE id = %s", (invoice_id,)).fetchone()[0])


def _signed(event: dict, secret: str = SECRET, when: float | None = None) -> tuple[bytes, dict]:
    body = json.dumps(event).encode()
    stamp = str(int(when or time.time()))
    sig = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={stamp},v1={sig}", "Content-Type": "application/json"}


def _event(tenant: str, invoice: str, amount: float, pi: str) -> dict:
    return {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_1",
                "payment_intent": pi,
                "payment_status": "paid",
                "amount_total": int(amount * 100),
                "metadata": {"tenant_id": tenant, "invoice_id": invoice},
            }
        },
    }


def test_the_pay_link_points_at_this_app_and_opens_stripe(client: TestClient, monkeypatch) -> None:
    sent = _sent_invoice(client)
    assert sent["pay_link"].startswith("https://api.test/v1/pay/")
    seen = {}

    def fake_post(url, data=None, headers=None, timeout=None):
        seen.update(data or {})
        seen["key"] = (headers or {}).get("Idempotency-Key")

        class Response:
            status_code = 200

            def json(self):
                return {
                    "id": "cs_pay_1",
                    "url": "https://checkout.stripe.test/c/1",
                    "status": "open",
                    "expires_at": int(time.time()) + 3600,
                }

        return Response()

    monkeypatch.setattr("northcrest_adapters.stripe_http.httpx.post", fake_post)
    response = client.get(sent["pay_link"].replace("https://api.test", ""), follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "https://checkout.stripe.test/c/1"
    assert seen["metadata[invoice_id]"] == sent["id"]
    assert seen["line_items[0][price_data][unit_amount]"] == "30000"


def test_a_wrong_or_missing_pay_token_finds_nothing(client: TestClient) -> None:
    assert client.get("/v1/pay/" + "x" * 32, follow_redirects=False).status_code == 404
    assert client.get("/v1/pay/short", follow_redirects=False).status_code == 404


def test_without_stripe_keys_the_pay_page_says_so(client: TestClient, monkeypatch) -> None:
    sent = _sent_invoice(client, 300)
    monkeypatch.delenv("STRIPE_SECRET_KEY")
    response = client.get(sent["pay_link"].replace("https://api.test", ""), follow_redirects=False)
    assert response.status_code == 200
    assert "not turned on" in response.text
    assert "Summit Peak" in response.text
    assert "$300.00" in response.text
    assert "Pay test job" in response.text


def test_a_signed_payment_marks_the_invoice_paid_once(client: TestClient) -> None:
    sent = _sent_invoice(client, 300)
    body, headers = _signed(_event(_tenant_of(sent["id"]), sent["id"], 100, "pi_a"))
    assert client.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "recorded"
    again = client.post("/v1/webhooks/stripe", content=body, headers=headers).json()
    assert again["result"] == "duplicate"
    row = client.get(f"/v1/billing/receivables/{sent['id']}").json()
    assert row["state"] == "partially_paid" and row["balance"] == 200
    body, headers = _signed(_event(_tenant_of(sent["id"]), sent["id"], 200, "pi_b"))
    client.post("/v1/webhooks/stripe", content=body, headers=headers)
    row = client.get(f"/v1/billing/receivables/{sent['id']}").json()
    assert row["state"] == "paid" and row["payments"][0]["method"] == "card"


def test_a_bad_signature_or_old_timestamp_is_refused(client: TestClient) -> None:
    sent = _sent_invoice(client)
    event = _event(_tenant_of(sent["id"]), sent["id"], 300, "pi_c")
    body, headers = _signed(event, secret="whsec_wrong")
    assert client.post("/v1/webhooks/stripe", content=body, headers=headers).status_code == 400
    body, headers = _signed(event, when=time.time() - 3600)
    assert client.post("/v1/webhooks/stripe", content=body, headers=headers).status_code == 400
    assert client.get(f"/v1/billing/receivables/{sent['id']}").json()["balance"] == 300


def test_an_overpayment_is_flagged_not_applied(client: TestClient) -> None:
    sent = _sent_invoice(client, 300)
    body, headers = _signed(_event(_tenant_of(sent["id"]), sent["id"], 500, "pi_d"))
    assert client.post("/v1/webhooks/stripe", content=body, headers=headers).json()["result"] == "review"
    assert client.get(f"/v1/billing/receivables/{sent['id']}").json()["balance"] == 300


def test_other_events_are_ignored_and_amounts_are_cents() -> None:
    assert stripe_pay.paid_checkout({"type": "charge.refunded"}) is None
    assert stripe_pay.paid_checkout({"type": "checkout.session.completed", "data": {"object": {"payment_status": "unpaid", "metadata": {}}}}) is None
    assert stripe_pay.cents(19.99) == 1999
