"""dispatch_and_schedule live on Postgres: the scorer reads real technicians and jobs, an assignment moves the appointment, and gates wait for people."""

import os
from datetime import UTC, datetime, timedelta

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
DAY = (datetime.now(UTC) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
START = DAY.replace(hour=15)


def _login() -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": OWNER, "password": StaffLogin().password_for(OWNER)})
    if response.status_code != 200:
        pytest.skip("seed data is not loaded")
    return client


class Fixture:
    """Two live technicians, a customer who has consented, and helpers that add jobs with an appointment."""

    def __init__(self, admin) -> None:
        self.admin = admin
        self.tenant = str(admin.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0])
        admin.execute("UPDATE technicians SET active = false WHERE full_name NOT LIKE 'Test %%'")
        self.ann = self._tech("Test Ann", "lead")
        self.bob = self._tech("Test Bob", "tech")
        self.contact = str(
            admin.execute("INSERT INTO contacts (tenant_id, full_name, phone) VALUES (%s, 'Test Sam', '+17025550177') RETURNING id", (self.tenant,)).fetchone()[
                0
            ]
        )
        admin.execute(
            "INSERT INTO consent_records (tenant_id, phone, channel, granted, source) VALUES (%s, '+17025550177', 'sms', true, 'test')", (self.tenant,)
        )

    def _tech(self, name: str, level: str) -> str:
        return str(
            self.admin.execute(
                """
                INSERT INTO technicians (tenant_id, full_name, skills, zones, zone, level, on_shift, shift_end, gps_zone, gps_confidence, gps_at)
                VALUES (%s, %s, '{hvac}', '{central}', 'central', %s, true, %s, 'central', 0.9, now()) RETURNING id
                """,
                (self.tenant, name, level, DAY.replace(hour=23)),
            ).fetchone()[0]
        )

    def job(self, title: str, start: datetime, priority: str = "P4", tech: str | None = None) -> str:
        appt = self.admin.execute(
            "INSERT INTO appointments (tenant_id, contact_id, technician_id, starts_at, ends_at, status, title) "
            "VALUES (%s, %s, %s, %s, %s, 'booked', %s) RETURNING id",
            (self.tenant, self.contact, tech, start, start + timedelta(hours=1), title),
        ).fetchone()[0]
        return str(
            self.admin.execute(
                "INSERT INTO jobs (tenant_id, contact_id, technician_id, appointment_id, title, status, priority, service, skill, zone) "
                "VALUES (%s, %s, %s, %s, %s, 'scheduled', %s, 'tune_up', 'hvac', 'central') RETURNING id",
                (self.tenant, self.contact, tech, appt, title, priority),
            ).fetchone()[0]
        )

    def tech_of(self, job: str) -> str | None:
        row = self.admin.execute("SELECT technician_id FROM jobs WHERE id = %s", (job,)).fetchone()[0]
        return str(row) if row else None


def _clean(admin) -> None:
    ids = "(SELECT id FROM engine_runs WHERE idempotency_key LIKE 'dispatch_and_schedule:%')"
    for sql in (
        f"DELETE FROM tasks WHERE run_id IN {ids}",
        f"DELETE FROM engine_approvals WHERE run_id IN {ids}",
        f"DELETE FROM engine_steps WHERE run_id IN {ids}",
        "DELETE FROM engine_runs WHERE idempotency_key LIKE 'dispatch_and_schedule:%'",
        "DELETE FROM jobs WHERE title LIKE 'Test %'",
        "DELETE FROM appointments WHERE title LIKE 'Test %'",
        "DELETE FROM technicians WHERE full_name LIKE 'Test %'",
        "DELETE FROM consent_records WHERE phone = '+17025550177'",
        "DELETE FROM contacts WHERE full_name = 'Test Sam'",
        "DELETE FROM action_log WHERE tool LIKE 'workflow:dispatch_and_schedule%'",
        "DELETE FROM events WHERE name IN ('job_dispatched', 'eta_sent', 'lateness_detected', 'bulk_reassigned', 'fee_applied')",
        "UPDATE technicians SET active = true",
    ):
        admin.execute(sql)
    admin.commit()


@pytest.fixture()
def world():
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)
        yield Fixture(admin)
        admin.rollback()
        _clean(admin)


def _start(client: TestClient, key: str, **payload) -> dict:
    response = client.post("/v1/engine/dispatch/runs", json={"idempotency_key": key, "payload": {"day": DAY.date().isoformat(), **payload}})
    assert response.status_code == 201, response.text
    return response.json()


def test_a_routine_job_is_assigned_and_its_appointment_follows(world: Fixture) -> None:
    world.admin.commit()
    job = world.job("Test tune-up", START)
    world.admin.commit()
    run = _start(_login(), "live-1", kind="dispatch", job_id=job)
    assert run["status"] == "succeeded"
    with psycopg.connect(MIGRATE) as admin:
        tech, appt_tech = admin.execute(
            "SELECT j.technician_id, a.technician_id FROM jobs j JOIN appointments a ON a.id = j.appointment_id WHERE j.id = %s", (job,)
        ).fetchone()
    assert str(tech) in (world.ann, world.bob) and tech == appt_tech


def test_an_emergency_never_auto_dispatches_and_goes_to_a_dispatcher(world: Fixture) -> None:
    job = world.job("Test no heat", START, priority="urgent")
    world.admin.commit()
    client = _login()
    run = _start(client, "live-2", kind="dispatch", job_id=job)
    assert [t["step_key"] for t in client.get("/v1/engine/tasks").json()["items"] if t["run_id"] == run["run_id"]] == ["assign_task"]
    with psycopg.connect(MIGRATE) as admin:
        assert admin.execute("SELECT technician_id FROM jobs WHERE id = %s", (job,)).fetchone()[0] is None


def test_a_call_out_moves_every_job_in_one_batch_only_after_approval(world: Fixture) -> None:
    first, second = world.job("Test a", START, tech=world.ann), world.job("Test b", START + timedelta(hours=3), tech=world.ann)
    world.admin.commit()
    client = _login()
    run = _start(client, "live-3", kind="call_out", job_id="", tech_id=world.ann)
    assert run["status"] == "waiting" and world.tech_of(first) == world.ann
    approval = next(a for a in client.get("/v1/engine/approvals").json()["items"] if a["run_id"] == run["run_id"])
    assert approval["step_key"] == "callout_gate" and approval["can_answer"] is True
    done = client.post(f"/v1/engine/approvals/{approval['id']}/decide", json={"approved": True, "seen_hash": approval["payload_hash"]})
    assert done.status_code == 200, done.text
    assert world.tech_of(first) == world.bob and world.tech_of(second) == world.bob


def test_a_late_job_with_no_check_in_starts_one_late_run_and_texts_once(world: Fixture) -> None:
    job = world.job("Test late", datetime.now(UTC) - timedelta(minutes=40), tech=world.ann)
    world.admin.commit()
    client = _login()
    assert client.post("/v1/engine/sweep").json()["late_runs_started"] >= 1
    client.post("/v1/engine/sweep")
    with psycopg.connect(MIGRATE) as admin:
        runs = admin.execute("SELECT count(*) FROM engine_runs WHERE idempotency_key = %s", (f"dispatch_and_schedule:late:{job}",)).fetchone()[0]
        late = admin.execute("SELECT count(*) FROM events WHERE name = 'lateness_detected'").fetchone()[0]
    assert runs == 1 and late == 1
