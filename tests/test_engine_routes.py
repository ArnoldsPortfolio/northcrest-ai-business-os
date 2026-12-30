"""lead_response live on Postgres: runs, tasks and approvals over HTTP, with the role and tenant taken from the session."""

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
OWNER, DISPATCHER, TECH = "jordan.hale@summitpeak.example", "casey.nguyen@summitpeak.example", "riley.brooks@summitpeak.example"
CALLER = "(702) 555-0101"  # has an SMS grant in the seed data
GAS = {"channel": "text", "name": "Pat Lee", "phone": CALLER, "address": "12 Oak Street", "postal_code": "89101", "message": "I smell gas in the kitchen"}
NEW_CALLER = "(702) 555-0177"  # a consenting number with no open job
MISSED = {
    "channel": "call",
    "call_status": "missed",
    "name": "Sam Ortiz",
    "phone": NEW_CALLER,
    "address": "44 Pine Street",
    "postal_code": "89101",
    "message": "",
}


def _login(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    if response.status_code != 200:
        pytest.skip("seed data is not loaded")
    return client


@pytest.fixture(autouse=True)
def clean():
    with psycopg.connect(MIGRATE) as admin:
        tenant = admin.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0]
        admin.execute("INSERT INTO consent_records (tenant_id, phone, channel, granted, source) VALUES (%s, '+17025550177', 'sms', true, 'test')", (tenant,))
        admin.execute("INSERT INTO texting_settings (tenant_id) VALUES (%s) ON CONFLICT (tenant_id) DO NOTHING", (tenant,))
        was = admin.execute("SELECT quiet_start, quiet_end FROM texting_settings WHERE tenant_id = %s", (tenant,)).fetchone()
        admin.execute(
            "UPDATE texting_settings SET quiet_start = '00:00', quiet_end = '00:00' WHERE tenant_id = %s", (tenant,)
        )  # never quiet, so the run time does not matter
        admin.commit()
    yield
    with psycopg.connect(MIGRATE) as admin:
        admin.execute("UPDATE texting_settings SET quiet_start = %s, quiet_end = %s WHERE tenant_id = %s", (*was, tenant))
        admin.commit()
    with psycopg.connect(MIGRATE) as admin:
        admin.execute("DELETE FROM consent_records WHERE phone = '+17025550177'")
        admin.execute("DELETE FROM contacts WHERE phone = '+17025550177'")
        admin.execute("DELETE FROM leads WHERE contact_id NOT IN (SELECT id FROM contacts)")
        ids = "(SELECT id FROM engine_runs WHERE idempotency_key LIKE 'lead_response:routes-%')"
        for sql in (
            f"DELETE FROM tasks WHERE run_id IN {ids}",
            f"DELETE FROM engine_approvals WHERE run_id IN {ids}",
            f"DELETE FROM engine_steps WHERE run_id IN {ids}",
            "DELETE FROM engine_runs WHERE idempotency_key LIKE 'lead_response:routes-%'",
            "DELETE FROM action_log WHERE tool LIKE 'workflow:lead_response%'",
            "DELETE FROM events WHERE name IN ('lead_text_sent', 'lead_flag', 'lead_closed', 'emergency_paged', 'lead_source', 'call_missed')",
            "DELETE FROM events WHERE name IN ('first_response', 'lead_merged', 'lead_response_finished')",
        ):
            admin.execute(sql)
        admin.commit()


def test_a_missed_call_texts_back_once_and_opens_a_callback_task() -> None:
    owner = _login(OWNER)
    first = owner.post("/v1/engine/lead-response/runs", json={"idempotency_key": "routes-1", "payload": MISSED})
    assert first.status_code == 201, first.text
    again = owner.post("/v1/engine/lead-response/runs", json={"idempotency_key": "routes-1", "payload": MISSED})
    assert again.json()["run_id"] == first.json()["run_id"]
    runs = owner.get("/v1/engine/runs", params={"workflow": "lead_response"}).json()["items"]
    assert any(r["id"] == first.json()["run_id"] and r["customer"] == "Sam Ortiz" for r in runs)
    tasks = [t for t in owner.get("/v1/engine/tasks").json()["items"] if t["run_id"] == first.json()["run_id"]]
    assert [t["step_key"] for t in tasks] == ["callback_p3"] and tasks[0]["assigned_role"] == "dispatcher"
    with psycopg.connect(MIGRATE) as admin:
        sent = admin.execute("SELECT count(*) FROM events WHERE name = 'lead_text_sent'").fetchone()[0]
    assert sent == 1


def test_a_person_finishes_the_task_and_the_run_ends() -> None:
    dispatcher = _login(DISPATCHER)
    run = dispatcher.post("/v1/engine/lead-response/runs", json={"idempotency_key": "routes-2", "payload": MISSED}).json()["run_id"]
    done = dispatcher.post(f"/v1/engine/runs/{run}/tasks/callback_p3/complete")
    assert done.status_code == 200 and done.json()["status"] == "succeeded"
    assert not [t for t in dispatcher.get("/v1/engine/tasks").json()["items"] if t["run_id"] == run]


def test_a_gas_smell_pages_and_goes_to_people_with_no_marketing_path() -> None:
    owner = _login(OWNER)
    run = owner.post("/v1/engine/lead-response/runs", json={"idempotency_key": "routes-3", "payload": GAS}).json()["run_id"]
    steps = [t["step_key"] for t in owner.get("/v1/engine/tasks").json()["items"] if t["run_id"] == run]
    assert steps == ["emergency_task"]
    with psycopg.connect(MIGRATE) as admin:
        assert admin.execute("SELECT count(*) FROM events WHERE name = 'emergency_paged'").fetchone()[0] == 1


def test_a_number_that_sent_stop_is_not_texted() -> None:
    owner = _login(OWNER)
    with psycopg.connect(MIGRATE) as admin:
        tenant = admin.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0]
        admin.execute(
            "INSERT INTO consent_records (tenant_id, phone, channel, granted, source, created_at) "
            "VALUES (%s, '+17025550177', 'sms', false, 'stop', now() + interval '1 minute')",
            (tenant,),
        )
        admin.commit()
    try:
        owner.post("/v1/engine/lead-response/runs", json={"idempotency_key": "routes-4", "payload": MISSED})
        with psycopg.connect(MIGRATE) as admin:
            assert admin.execute("SELECT count(*) FROM events WHERE name = 'lead_text_sent'").fetchone()[0] == 0
    finally:
        with psycopg.connect(MIGRATE) as admin:
            admin.execute("DELETE FROM consent_records WHERE source = 'stop' AND phone = '+17025550177'")
            admin.commit()


def test_technicians_are_refused_and_the_tenant_cannot_be_chosen() -> None:
    assert _login(TECH).get("/v1/engine/runs").status_code == 403
    owner = _login(OWNER)
    res = owner.post(
        "/v1/engine/lead-response/runs", json={"idempotency_key": "routes-5", "payload": MISSED, "tenant_id": "00000000-0000-0000-0000-000000000099"}
    )
    assert res.status_code == 201
    with psycopg.connect(MIGRATE) as admin:
        tenant = admin.execute("SELECT tenant_id FROM engine_runs WHERE idempotency_key = 'lead_response:routes-5'").fetchone()[0]
        assert str(tenant) != "00000000-0000-0000-0000-000000000099"


def test_openapi_lists_the_engine_routes() -> None:
    paths = app.openapi()["paths"]
    assert "/v1/engine/approvals/{approval_id}/decide" in paths and "/v1/engine/lead-response/runs" in paths
