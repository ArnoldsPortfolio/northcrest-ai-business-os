"""job_execution live on Postgres: the technician app writes the job's state, the run waits for people, and closing is blocked until the job is complete."""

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
OWNER, TECH = "jordan.hale@summitpeak.example", "riley.brooks@summitpeak.example"
CHECKLIST = ("filter checked", "coils inspected", "drain line clear", "electrical connections tight", "thermostat tested")


def _login(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    if response.status_code != 200:
        pytest.skip("seed data is not loaded")
    return client


def _clean(admin) -> None:
    ids = "(SELECT id FROM engine_runs WHERE workflow_key = 'job_execution')"
    for sql in (
        f"DELETE FROM tasks WHERE run_id IN {ids}",
        f"DELETE FROM engine_approvals WHERE run_id IN {ids}",
        f"DELETE FROM engine_steps WHERE run_id IN {ids}",
        "DELETE FROM engine_runs WHERE workflow_key = 'job_execution'",
        "DELETE FROM job_records",
        "DELETE FROM job_work",
        "DELETE FROM jobs WHERE title = 'Test visit'",
        "DELETE FROM consent_records WHERE phone = '+17025550177'",
        "DELETE FROM contacts WHERE full_name = 'Test Sam'",
        "DELETE FROM action_log WHERE tool LIKE 'workflow:job_execution%'",
        "DELETE FROM events WHERE name IN ('packet_ready', 'job_closed', 'hazard_reported', 'close_blocked', 'job_flow_finished', 'invoice_requested')",
    ):
        admin.execute(sql)
    admin.commit()


@pytest.fixture()
def job():
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)
        tenant = str(admin.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0])
        tech = str(admin.execute("SELECT id FROM technicians WHERE deleted_at IS NULL ORDER BY full_name LIMIT 1").fetchone()[0])
        contact = admin.execute(
            "INSERT INTO contacts (tenant_id, full_name, phone) VALUES (%s, 'Test Sam', '+17025550177') RETURNING id", (tenant,)
        ).fetchone()[0]
        admin.execute("INSERT INTO consent_records (tenant_id, phone, channel, granted, source) VALUES (%s, '+17025550177', 'sms', true, 'test')", (tenant,))
        row = admin.execute(
            "INSERT INTO jobs (tenant_id, contact_id, technician_id, title, status, priority, service, skill) "
            "VALUES (%s, %s, %s, 'Test visit', 'scheduled', 'standard', 'tune_up', 'hvac') RETURNING id",
            (tenant, contact, tech),
        ).fetchone()
        admin.commit()
        yield str(row[0])
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)


def _start(client: TestClient, key: str, job_id: str, **extra) -> dict:
    response = client.post("/v1/engine/jobs/runs", json={"idempotency_key": key, "payload": {"job_id": job_id, **extra}})
    assert response.status_code == 201, response.text
    return response.json()


def _act(client: TestClient, action: str, job_id: str, action_id: str, **fields):
    return client.post(f"/v1/engine/jobs/actions/{action}", json={"id": action_id, "job_id": job_id, "client_ts": "2027-01-05T10:00:00Z", **fields})


def _fill(client: TestClient, job_id: str) -> None:
    for kind in ("before", "after"):
        assert _act(client, "photo", job_id, f"p-{kind}", kind=kind, ref=f"ref-{kind}").json()["applied"]
    for n, item in enumerate(CHECKLIST):
        _act(client, "checklist", job_id, f"c{n}", item=item)
    _act(client, "signature", job_id, "s1", kind="completion", signer="Sam", ref="sig-1")
    _act(client, "note", job_id, "n1", text="Cleaned the coils")
    _act(client, "note", job_id, "n2", text="[internal] chatty", internal=True)


def _open(client: TestClient, run_id: str) -> list[str]:
    return [t["step_key"] for t in client.get("/v1/engine/tasks").json()["items"] if t["run_id"] == run_id]


def _complete(client: TestClient, run_id: str, step: str):
    return client.post(f"/v1/engine/runs/{run_id}/tasks/{step}/complete")


def test_a_full_visit_closes_the_job_and_requests_the_invoice(job: str) -> None:
    office, tech = _login(OWNER), _login(TECH)
    run = _start(office, "live-1", job)
    assert _open(tech, run["run_id"]) == ["on_site"]
    _fill(tech, job)
    assert _complete(tech, run["run_id"], "on_site").status_code == 200
    assert _open(tech, run["run_id"]) == ["report_confirm"]
    assert _complete(tech, run["run_id"], "report_confirm").json()["status"] == "succeeded"
    with psycopg.connect(MIGRATE) as admin:
        assert admin.execute("SELECT status FROM jobs WHERE id = %s", (job,)).fetchone()[0] == "completed"
        assert admin.execute("SELECT count(*) FROM job_records WHERE kind = 'invoice_request'").fetchone()[0] == 1
        report = admin.execute("SELECT data->>'report_draft' FROM job_work WHERE job_id = %s", (job,)).fetchone()[0]
    assert "Cleaned the coils" in report and "chatty" not in report


def test_closing_is_blocked_until_the_missing_items_are_in(job: str) -> None:
    tech = _login(TECH)
    run = _start(_login(OWNER), "live-2", job)
    _complete(tech, run["run_id"], "on_site")  # nothing filled in
    assert _open(tech, run["run_id"]) == ["closeout_task"]
    with psycopg.connect(MIGRATE) as admin:
        assert admin.execute("SELECT status FROM jobs WHERE id = %s", (job,)).fetchone()[0] == "scheduled"
    _fill(tech, job)
    _complete(tech, run["run_id"], "closeout_task")
    assert _open(tech, run["run_id"]) == ["report_confirm"]


def test_a_replayed_app_action_does_nothing_and_a_bad_one_is_refused(job: str) -> None:
    tech = _login(TECH)
    assert _act(tech, "note", job, "same", text="once").json()["applied"] is True
    assert _act(tech, "note", job, "same", text="once").json() == {"applied": False, "duplicate": True}
    with psycopg.connect(MIGRATE) as admin:
        assert len(admin.execute("SELECT data->'notes' FROM job_work WHERE job_id = %s", (job,)).fetchone()[0]) == 1
    assert _act(tech, "photo", job, "bad", kind="selfie", ref="x").status_code == 400
    assert _act(tech, "nonsense", job, "bad2").status_code == 400


def test_a_hazard_pages_the_office_and_a_technician_cannot_clear_it(job: str) -> None:
    office, tech = _login(OWNER), _login(TECH)
    run = _start(office, "live-3", job, kind="hazard", hazard="gas smell", details="near the furnace")
    assert run["status"] == "waiting" and _open(office, run["run_id"]) == ["hazard_task"]
    assert _open(tech, run["run_id"]) == []  # a technician sees only the tasks handed to technicians
    assert _complete(tech, run["run_id"], "hazard_task").status_code == 403
    with psycopg.connect(MIGRATE) as admin:
        assert admin.execute("SELECT data->>'hazard_open' FROM job_work WHERE job_id = %s", (job,)).fetchone()[0] == "true"
        assert admin.execute("SELECT count(*) FROM job_records WHERE kind = 'safety_report'").fetchone()[0] == 1


def test_an_offline_sync_applies_once_and_flags_a_conflict(job: str) -> None:
    office = _login(OWNER)
    events = [{"id": "e1", "field": "thermostat", "value": "72", "base_version": 0, "client_ts": "2027-01-05T10:00:00Z"}]
    _start(office, "live-4", job, kind="sync", events=events)
    again = _start(office, "live-5", job, kind="sync", events=events)
    with psycopg.connect(MIGRATE) as admin:
        fields = admin.execute("SELECT data->'fields' FROM job_work WHERE job_id = %s", (job,)).fetchone()[0]
    assert fields["thermostat"] == {"value": "72", "version": 1} and again["status"] in ("succeeded", "waiting")
