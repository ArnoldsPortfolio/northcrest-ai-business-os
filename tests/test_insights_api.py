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


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text


def _forget_vendors() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM vendors WHERE name LIKE 'Test Vendor%'")


@pytest.fixture(autouse=True)
def _clean_briefings():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM briefings")
        conn.execute("DELETE FROM briefing_email_optin")


def test_the_owner_sees_the_overview_and_details(client: TestClient) -> None:
    _login(client, OWNER)
    overview = client.get("/v1/insights/overview")
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["briefing"]["kind"] in {"morning", "evening"} and body["briefing"]["text"]
    again = client.get("/v1/insights/overview").json()
    assert again["briefing"] == body["briefing"]  # written once, then read back
    assert isinstance(body["recommendations"], list)
    details = client.get("/v1/insights/details").json()
    assert set(details) >= {"inbox", "finance", "sales", "reputation", "vendors", "recommendations"}
    assert set(details["finance"]["aging"]) == {"current", "1-30", "31-60", "60+"}


def test_a_vendor_is_added_validated_watched_and_ended(client: TestClient) -> None:
    _login(client, OWNER)
    try:
        assert client.post("/v1/insights/vendors", json={"name": ""}).status_code == 400
        assert client.post("/v1/insights/vendors", json={"name": "Test Vendor", "contract_end": "soon"}).status_code == 400
        soon = client.post("/v1/insights/vendors", json={"name": "Test Vendor A", "monthly_cost": 120, "contract_end": "2099-01-01"})
        assert soon.status_code == 200, soon.text
        listing = client.get("/v1/insights/vendors").json()
        assert any(item["name"] == "Test Vendor A" for item in listing["items"])
        assert client.post(f"/v1/insights/vendors/{soon.json()['id']}/end").status_code == 200
        assert client.post("/v1/insights/vendors/not-an-id/end").status_code == 404
    finally:
        _forget_vendors()


def test_signed_out_and_technician_are_refused(client: TestClient) -> None:
    assert client.get("/v1/insights/overview").status_code in {401, 403}
    _login(client, "riley.brooks@summitpeak.example")
    assert client.get("/v1/insights/overview").status_code == 403
    assert client.post("/v1/insights/vendors", json={"name": "Test Vendor B"}).status_code == 403


def test_the_owner_turns_the_briefing_email_on_and_off(client: TestClient) -> None:
    _login(client, OWNER)
    assert client.get("/v1/insights/briefing-email").json() == {"enabled": False}
    assert client.put("/v1/insights/briefing-email", json={"enabled": True}).json() == {"enabled": True}
    assert client.put("/v1/insights/briefing-email", json={"enabled": True}).status_code == 200  # twice is fine
    assert client.get("/v1/insights/briefing-email").json() == {"enabled": True}
    assert client.put("/v1/insights/briefing-email", json={"enabled": False}).status_code == 200
    assert client.get("/v1/insights/briefing-email").json() == {"enabled": False}


def _seed_payment() -> tuple[str, str]:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT tenant_id FROM users WHERE email = %s", (OWNER,)).fetchone()[0]
        contact = conn.execute("INSERT INTO contacts (tenant_id, full_name) VALUES (%s, 'Recon Test') RETURNING id", (tenant,)).fetchone()[0]
        invoice = conn.execute(
            "INSERT INTO invoices (tenant_id, contact_id, status, total_amount, balance_amount, due_on) "
            "VALUES (%s, %s, 'sent', 777.77, 777.77, '2026-12-01') RETURNING id",
            (tenant, contact),
        ).fetchone()[0]
        payment = conn.execute("INSERT INTO payments (tenant_id, amount, status) VALUES (%s, 777.77, 'succeeded') RETURNING id", (tenant,)).fetchone()[0]
    return str(payment), str(invoice)


def _forget_recon() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM payments WHERE amount = 777.77")
        conn.execute("DELETE FROM invoices WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = 'Recon Test')")
        conn.execute("DELETE FROM contacts WHERE full_name = 'Recon Test'")
        conn.execute("DELETE FROM action_log WHERE tool = 'match_payment'")


def test_an_unmatched_payment_is_suggested_then_matched_by_the_owner(client: TestClient) -> None:
    payment, invoice = _seed_payment()
    try:
        _login(client, OWNER)
        shown = client.get("/v1/insights/details").json()["finance"]
        mine = next(row for row in shown["unmatched"] if row["payment_id"] == payment)
        assert mine["confidence"] == "exact" and mine["matches"][0]["invoice_id"] == invoice
        assert shown["cash_flow"]["expected_in"] >= 777.77
        assert client.post("/v1/insights/reconcile", json={"payment_id": payment, "invoice_id": invoice}).json() == {"matched": True}
        again = client.post("/v1/insights/reconcile", json={"payment_id": payment, "invoice_id": invoice})
        assert again.status_code == 400  # already matched, so it cannot be applied twice
        with psycopg.connect(MIGRATE) as conn:
            assert conn.execute("SELECT status, balance_amount FROM invoices WHERE id = %s", (invoice,)).fetchone() == ("paid", 0)
            assert conn.execute("SELECT count(*) FROM action_log WHERE tool = 'match_payment'").fetchone()[0] == 2
    finally:
        _forget_recon()


def test_a_payment_larger_than_the_invoice_is_refused(client: TestClient) -> None:
    payment, invoice = _seed_payment()
    try:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("UPDATE invoices SET balance_amount = 100 WHERE id = %s", (invoice,))
        _login(client, OWNER)
        assert client.post("/v1/insights/reconcile", json={"payment_id": payment, "invoice_id": invoice}).status_code == 400
    finally:
        _forget_recon()


def _seed_action(title: str) -> str:
    from northcrest_assistant.actions import payload_hash

    args = {"title": title, "due_at": ""}
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT tenant_id FROM users WHERE email = %s", (OWNER,)).fetchone()[0]
        row = conn.execute(
            "INSERT INTO assistant_actions (tenant_id, kind, args, summary, payload_hash) VALUES (%s, 'create_task', %s, %s, %s) RETURNING id",
            (tenant, json.dumps(args), f"Create task: {title}", payload_hash("create_task", args)),
        ).fetchone()
    return str(row[0])


def _forget_actions() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM assistant_actions WHERE summary LIKE 'Create task: Approval test%'")
        conn.execute("DELETE FROM tasks WHERE title LIKE 'Approval test%'")
        conn.execute("DELETE FROM action_log WHERE summary LIKE 'Create task: Approval test%'")


def test_a_pending_card_can_be_deferred_then_edited_and_approved(client: TestClient) -> None:
    action = _seed_action("Approval test one")
    try:
        _login(client, OWNER)
        pending = client.get("/v1/assistant/approvals").json()["pending"]
        assert any(item["id"] == action and item["fields"]["title"] == "Approval test one" for item in pending)
        assert client.post(f"/v1/assistant/actions/{action}/defer", json={"hours": 2}).json()["status"] == "proposed"
        assert all(item["id"] != action for item in client.get("/v1/assistant/approvals").json()["pending"])
        done = client.post(f"/v1/assistant/actions/{action}/confirm", json={"edits": {"title": "Approval test edited"}}).json()
        assert done["status"] == "done"
        with psycopg.connect(MIGRATE) as conn:
            assert conn.execute("SELECT count(*) FROM tasks WHERE title = 'Approval test edited'").fetchone()[0] == 1
        assert client.post(f"/v1/assistant/actions/{action}/confirm").json()["status"] == "done"  # twice runs once
    finally:
        _forget_actions()


def test_an_expired_card_is_not_run_and_a_bad_edit_is_refused(client: TestClient) -> None:
    old = _seed_action("Approval test old")
    fresh = _seed_action("Approval test fresh")
    try:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("UPDATE assistant_actions SET expires_at = now() - interval '1 minute' WHERE id = %s", (old,))
        _login(client, OWNER)
        assert client.post(f"/v1/assistant/actions/{old}/confirm").json()["status"] == "expired"
        assert client.post(f"/v1/assistant/actions/{fresh}/confirm", json={"edits": {"title": "   "}}).status_code == 400
        with psycopg.connect(MIGRATE) as conn:
            assert conn.execute("SELECT count(*) FROM tasks WHERE title LIKE 'Approval test%'").fetchone()[0] == 0
    finally:
        _forget_actions()
