"""Two tenants stay isolated under the non-superuser app role. Forged ids cannot cross the line."""

import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.session import tenant_connection
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
A_OWNER = "jordan.hale@summitpeak.example"
B_OWNER = "taylor.ortiz@redmesa.example"
PASSWORD = "summit-peak-demo"


def _login(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return client


def _ids(rows: list[dict], key: str = "id") -> set[str]:
    return {str(row[key]) for row in rows}


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _seed_b() -> dict[str, str]:
    red = _tenant("red-mesa")
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        lead = conn.execute("SELECT id, status, problem FROM leads WHERE tenant_id = %s AND deleted_at IS NULL LIMIT 1", (red,)).fetchone()
        contact = conn.execute("SELECT id FROM contacts WHERE tenant_id = %s AND deleted_at IS NULL LIMIT 1", (red,)).fetchone()
        tech = conn.execute(
            """
            INSERT INTO technicians (tenant_id, full_name)
            VALUES (%s, 'Isolation Tech')
            RETURNING id
            """,
            (red,),
        ).fetchone()
        job = conn.execute(
            """
            INSERT INTO jobs (tenant_id, title, status)
            VALUES (%s, 'Isolation job', 'scheduled')
            RETURNING id, status
            """,
            (red,),
        ).fetchone()
        invoice = conn.execute(
            """
            INSERT INTO invoices (tenant_id, status, total_amount, balance_amount, title)
            VALUES (%s, 'draft', 120.00, 120.00, 'Isolation invoice')
            RETURNING id, title
            """,
            (red,),
        ).fetchone()
        appt = conn.execute(
            """
            INSERT INTO appointments (tenant_id, technician_id, starts_at, ends_at, status, title)
            VALUES (%s, %s, now() + interval '2 days', now() + interval '2 days 1 hour', 'booked', 'Isolation visit')
            RETURNING id
            """,
            (red, tech["id"]),
        ).fetchone()
        message = conn.execute(
            """
            INSERT INTO messages (tenant_id, direction, channel, body)
            VALUES (%s, 'inbound', 'sms', 'Isolation message from tenant B')
            RETURNING id
            """,
            (red,),
        ).fetchone()
        conn.commit()
    if lead is None or contact is None:
        pytest.skip("seed data is not loaded")
    owned = {
        "tenant": red,
        "lead": str(lead["id"]),
        "lead_status": str(lead["status"]),
        "lead_problem": str(lead["problem"]),
        "contact": str(contact["id"]),
        "job": str(job["id"]),
        "job_status": str(job["status"]),
        "invoice": str(invoice["id"]),
        "invoice_title": str(invoice["title"]),
        "appointment": str(appt["id"]),
        "message": str(message["id"]),
        "technician": str(tech["id"]),
    }
    return owned


def _cleanup_b(owned: dict[str, str]) -> None:
    with psycopg.connect(MIGRATE) as conn:
        conn.execute("DELETE FROM messages WHERE id = %s", (owned["message"],))
        conn.execute("DELETE FROM appointments WHERE id = %s", (owned["appointment"],))
        conn.execute("DELETE FROM invoices WHERE id = %s", (owned["invoice"],))
        conn.execute("DELETE FROM jobs WHERE id = %s", (owned["job"],))
        conn.execute("DELETE FROM technicians WHERE id = %s", (owned["technician"],))
        conn.commit()


def test_app_role_cannot_bypass_rls() -> None:
    with psycopg.connect(APP, row_factory=dict_row) as conn:
        role = conn.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user").fetchone()
        visible = conn.execute("SELECT count(*) AS n FROM leads").fetchone()
    assert role["rolsuper"] is False
    assert role["rolbypassrls"] is False
    assert visible["n"] == 0


def test_tenant_a_can_read_and_write_its_own_records() -> None:
    a = _login(A_OWNER)
    leads = a.get("/v1/leads")
    assert leads.status_code == 200
    assert leads.json()["items"]
    created = a.post(
        "/v1/simulator/leads",
        json={"name": "Casey Isolation", "phone": "7025550100", "email": "casey.isolation@example.test", "problem": "No cooling"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["lead_id"] in _ids(a.get("/v1/leads").json()["items"])


def test_tenant_a_cannot_see_or_change_tenant_b() -> None:
    owned = _seed_b()
    try:
        _assert_http_isolation(owned)
    finally:
        _cleanup_b(owned)


def _assert_http_isolation(owned: dict[str, str]) -> None:
    a = _login(A_OWNER)
    b = _login(B_OWNER)
    a_leads = a.get("/v1/leads").json()["items"]
    b_leads = b.get("/v1/leads").json()["items"]
    assert _ids(a_leads).isdisjoint(_ids(b_leads))
    assert owned["lead"] in _ids(b_leads)
    assert owned["lead"] not in _ids(a_leads)
    assert owned["job"] not in _ids(a.get("/v1/jobs").json()["items"])
    assert owned["invoice"] not in _ids(a.get("/v1/invoices").json()["items"])
    assert owned["appointment"] not in _ids(a.get("/v1/appointments").json()["items"])
    a_customers = {str(row.get("id") or row.get("contact_id") or "") for row in a.get("/v1/sales/customers").json().get("customers", [])}
    assert owned["contact"] not in a_customers

    created_task = b.post("/v1/dispatch/tasks", json={"title": f"Red Mesa task {uuid4()}", "due_at": ""})
    assert created_task.status_code in {200, 201}, created_task.text
    b_task = str(created_task.json().get("id") or created_task.json().get("task", {}).get("id") or "")
    thread = b.post("/v1/assistant/threads", json={"channel": "text"})
    assert thread.status_code in {200, 201}, thread.text
    b_thread = str(thread.json().get("id") or thread.json().get("thread", {}).get("id") or "")
    created_wf = b.post(
        "/v1/workflows",
        json={"name": "Isolation workflow", "nodes": [{"instance_key": "a", "node_key": "F1", "config": {}}], "edges": []},
    )
    b_workflow = ""
    if created_wf.status_code in {200, 201}:
        b_workflow = str(created_wf.json().get("id") or "")

    assert a.post(f"/v1/sales/leads/{owned['lead']}/stage", json={"stage": "lost", "lost_reason": "no"}).status_code in {403, 404}
    assert a.post(f"/v1/jobs/{owned['job']}/status", json={"status": "completed"}).status_code in {403, 404}
    assert a.get(f"/v1/billing/receivables/{owned['invoice']}").status_code in {403, 404}
    assert a.patch(f"/v1/billing/receivables/{owned['invoice']}", json={"title": "stolen"}).status_code in {403, 404, 422}
    assert a.post(f"/v1/dispatch/jobs/{owned['appointment']}/cancel").status_code in {403, 404}
    if b_task:
        assert a.patch(f"/v1/dispatch/tasks/{b_task}", json={"title": "stolen", "due_at": ""}).status_code in {403, 404}
        assert a.delete(f"/v1/dispatch/tasks/{b_task}").status_code in {403, 404}
    if b_thread:
        assert a.get(f"/v1/assistant/threads/{b_thread}").status_code in {403, 404}
        assert a.delete(f"/v1/assistant/threads/{b_thread}").status_code in {403, 404}
    if b_workflow:
        assert a.get(f"/v1/workflows/{b_workflow}").status_code in {403, 404}
        assert a.delete(f"/v1/workflows/{b_workflow}").status_code in {403, 404}

    forged = a.get("/v1/leads", headers={"X-Tenant-Id": owned["tenant"]})
    assert owned["lead"] not in _ids(forged.json()["items"])
    moved = a.post(
        f"/v1/sales/leads/{owned['lead']}/stage",
        json={"stage": "lost", "lost_reason": "no", "tenant_id": owned["tenant"]},
    )
    assert moved.status_code in {403, 404}

    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        lead = conn.execute("SELECT status, problem FROM leads WHERE id = %s", (owned["lead"],)).fetchone()
        job = conn.execute("SELECT status FROM jobs WHERE id = %s", (owned["job"],)).fetchone()
        invoice = conn.execute("SELECT title FROM invoices WHERE id = %s", (owned["invoice"],)).fetchone()
        appt = conn.execute("SELECT status FROM appointments WHERE id = %s", (owned["appointment"],)).fetchone()
        message = conn.execute("SELECT body FROM messages WHERE id = %s", (owned["message"],)).fetchone()
    assert lead["status"] == owned["lead_status"]
    assert lead["problem"] == owned["lead_problem"]
    assert job["status"] == owned["job_status"]
    assert invoice["title"] == owned["invoice_title"]
    assert appt["status"] == "booked"
    assert message["body"] == "Isolation message from tenant B"
    assert owned["job"] in _ids(b.get("/v1/jobs").json()["items"])
    assert owned["invoice"] in _ids(b.get("/v1/invoices").json()["items"])


def test_direct_sql_as_tenant_a_cannot_read_or_write_tenant_b() -> None:
    owned = _seed_b()
    try:
        _assert_sql_isolation(owned)
    finally:
        _cleanup_b(owned)


def _assert_sql_isolation(owned: dict[str, str]) -> None:
    summit = _tenant("summit-peak")
    with tenant_connection(APP, summit) as conn:
        seen = conn.execute("SELECT id FROM leads WHERE id = %s", (owned["lead"],)).fetchall()
        contacts = conn.execute("SELECT id FROM contacts WHERE id = %s", (owned["contact"],)).fetchall()
        jobs = conn.execute("SELECT id FROM jobs WHERE id = %s", (owned["job"],)).fetchall()
        invoices = conn.execute("SELECT id FROM invoices WHERE id = %s", (owned["invoice"],)).fetchall()
        messages = conn.execute("SELECT id FROM messages WHERE id = %s", (owned["message"],)).fetchall()
        updated = conn.execute("UPDATE leads SET problem = 'stolen' WHERE id = %s", (owned["lead"],)).rowcount
        deleted = conn.execute("DELETE FROM contacts WHERE id = %s", (owned["contact"],)).rowcount
        own = conn.execute("SELECT count(*) AS n FROM leads WHERE deleted_at IS NULL").fetchone()
        written = conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, phone, email, external_id)
            VALUES (app_tenant(), 'Isolation Own', '7025550101', 'own.isolation@example.test', %s)
            RETURNING id
            """,
            (f"iso-{uuid4()}",),
        ).fetchone()
    assert seen == []
    assert contacts == []
    assert jobs == []
    assert invoices == []
    assert messages == []
    assert updated == 0
    assert deleted == 0
    assert own["n"] >= 1
    assert written is not None
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        still = conn.execute("SELECT problem FROM leads WHERE id = %s", (owned["lead"],)).fetchone()
        contact = conn.execute("SELECT id FROM contacts WHERE id = %s", (owned["contact"],)).fetchone()
    assert still["problem"] == owned["lead_problem"]
    assert contact is not None
