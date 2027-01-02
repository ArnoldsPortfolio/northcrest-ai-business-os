"""invoice_to_cash live on Postgres: an invoice is a row, a payment posts once, gates wait for people, and nothing moves real money."""

import json
import os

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
TOTAL = 254.0  # labor 200 + parts 50 + 8% tax on parts


def _login(email: str = OWNER) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    if response.status_code != 200:
        pytest.skip("seed data is not loaded")
    return client


def _clean(admin) -> None:
    ids = "(SELECT id FROM engine_runs WHERE workflow_key = 'invoice_to_cash')"
    for sql in (
        f"DELETE FROM tasks WHERE run_id IN {ids}",
        f"DELETE FROM engine_approvals WHERE run_id IN {ids}",
        f"DELETE FROM engine_steps WHERE run_id IN {ids}",
        "DELETE FROM engine_runs WHERE workflow_key = 'invoice_to_cash'",
        "DELETE FROM payments WHERE external_id LIKE 'test-%'",
        "DELETE FROM job_records",
        "UPDATE invoices SET supersedes = NULL WHERE title LIKE 'Invoice for %'",
        "DELETE FROM invoices WHERE title LIKE 'Invoice for %'",
        "DELETE FROM quotes WHERE title = 'Test accepted'",
        "DELETE FROM job_work",
        "DELETE FROM jobs WHERE title = 'Test visit'",
        "DELETE FROM consent_records WHERE phone = '+17025550177'",
        "DELETE FROM contacts WHERE full_name = 'Test Sam'",
        "DELETE FROM action_log WHERE tool LIKE 'workflow:invoice_to_cash%'",
        "DELETE FROM events WHERE name LIKE 'invoice_%' OR name LIKE 'payment_%' OR name LIKE 'late_fee%'",
    ):
        admin.execute(sql)
    admin.commit()


@pytest.fixture()
def ids():
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)
        tenant = str(admin.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0])
        sql = "INSERT INTO contacts (tenant_id, full_name, phone) VALUES (%s, 'Test Sam', '+17025550177') RETURNING id"
        contact = str(admin.execute(sql, (tenant,)).fetchone()[0])
        admin.execute("INSERT INTO consent_records (tenant_id, phone, channel, granted, source) VALUES (%s, '+17025550177', 'sms', true, 'test')", (tenant,))
        job = str(
            admin.execute(
                "INSERT INTO jobs (tenant_id, contact_id, title, status, priority) VALUES (%s, %s, 'Test visit', 'completed', 'standard') RETURNING id",
                (tenant, contact),
            ).fetchone()[0]
        )
        admin.execute(
            "INSERT INTO job_work (tenant_id, job_id, data) VALUES (%s, %s, %s::jsonb)", (tenant, job, json.dumps({"labor": 200, "parts": 50, "fees": 0}))
        )
        admin.commit()
        yield {"job": job, "customer": contact, "tenant": tenant}
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)


def _estimate(ids: dict, total: float) -> None:
    with psycopg.connect(MIGRATE) as admin:
        admin.execute(
            "INSERT INTO quotes (tenant_id, contact_id, title, status, total_amount, doc) VALUES (%s, %s, 'Test accepted', 'accepted', %s, %s::jsonb)",
            (ids["tenant"], ids["customer"], total, json.dumps({"job_id": ids["job"]})),
        )
        admin.commit()


def _start(client: TestClient, key: str, **payload) -> dict:
    response = client.post("/v1/engine/invoices/runs", json={"idempotency_key": key, "payload": payload})
    assert response.status_code == 201, response.text
    return response.json()


def _invoices() -> list[tuple]:
    with psycopg.connect(MIGRATE) as admin:
        return admin.execute(
            "SELECT id, status, total_amount, balance_amount, version FROM invoices WHERE title LIKE 'Invoice for %' ORDER BY version"
        ).fetchall()


def _draft(client: TestClient, ids: dict, key: str) -> dict:
    return _start(client, key, kind="draft", job_id=ids["job"], customer_id=ids["customer"])


def test_an_invoice_matching_the_signed_estimate_is_sent_with_no_person(ids: dict) -> None:
    _estimate(ids, TOTAL)
    _draft(_login(), ids, "live-1")
    ((_, status, total, balance, _),) = _invoices()
    assert (status, float(total), float(balance)) == ("sent", TOTAL, TOTAL)


def test_an_invoice_that_differs_from_the_estimate_waits_for_an_owner(ids: dict) -> None:
    _estimate(ids, 200.0)
    client = _login()
    run = _draft(client, ids, "live-2")
    assert _invoices()[0][1] == "draft"
    approval = next(a for a in client.get("/v1/engine/approvals").json()["items"] if a["run_id"] == run["run_id"])
    assert approval["step_key"] == "diff_gate"
    assert client.post(f"/v1/engine/approvals/{approval['id']}/decide", json={"approved": True, "seen_hash": approval["payload_hash"]}).status_code == 200
    assert _invoices()[0][1] == "sent"


def test_a_payment_posts_once_and_a_partial_payment_leaves_a_balance(ids: dict) -> None:
    _estimate(ids, TOTAL)
    client = _login()
    _draft(client, ids, "live-3")
    inv = str(_invoices()[0][0])
    _start(client, "live-4", kind="payment", invoice_id=inv, payment_id="test-pay1", amount=100.0, method="card")
    _start(client, "live-5", kind="payment", invoice_id=inv, payment_id="test-pay1", amount=100.0, method="card")  # the same payment again
    ((_, status, _, balance, _),) = _invoices()
    assert (status, float(balance)) == ("partially_paid", TOTAL - 100.0)
    with psycopg.connect(MIGRATE) as admin:
        assert admin.execute("SELECT count(*) FROM payments WHERE external_id = 'test-pay1'").fetchone()[0] == 1
    _start(client, "live-6", kind="payment", invoice_id=inv, payment_id="test-pay2", amount=TOTAL - 100.0, method="card")
    assert (_invoices()[0][1], float(_invoices()[0][3])) == ("paid", 0.0)


def test_a_payment_larger_than_the_balance_is_held_not_posted(ids: dict) -> None:
    _estimate(ids, TOTAL)
    client = _login()
    _draft(client, ids, "live-7")
    inv = str(_invoices()[0][0])
    _start(client, "live-8", kind="payment", invoice_id=inv, payment_id="test-big", amount=999.0, method="card")
    assert float(_invoices()[0][3]) == TOTAL
    with psycopg.connect(MIGRATE) as admin:
        assert admin.execute("SELECT data->>'problem' FROM job_records WHERE kind = 'held_payment'").fetchone()[0] == "more_than_balance"


def test_an_approved_refund_fails_visibly_because_no_provider_is_connected(ids: dict) -> None:
    _estimate(ids, TOTAL)
    client = _login()
    _draft(client, ids, "live-9")
    inv = str(_invoices()[0][0])
    _start(client, "live-10", kind="payment", invoice_id=inv, payment_id="test-pay3", amount=TOTAL, method="card")
    run = _start(client, "live-11", kind="refund", invoice_id=inv, payment_id="test-pay3", amount=50.0)
    approval = next((a for a in client.get("/v1/engine/approvals").json()["items"] if a["run_id"] == run["run_id"]), None)
    assert approval is not None and approval["step_key"] == "refund_gate"
    client.post(f"/v1/engine/approvals/{approval['id']}/decide", json={"approved": True, "seen_hash": approval["payload_hash"]})
    with psycopg.connect(MIGRATE) as admin:
        status, error = admin.execute("SELECT status, error FROM engine_runs WHERE id = %s", (run["run_id"],)).fetchone()
    assert status == "failed" and "not connected" in error
