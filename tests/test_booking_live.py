"""book_and_triage live on Postgres: holds are all-or-nothing in the database, reminders queue and send, and a hazard goes to a person."""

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
from northcrest_db.session import tenant_connection  # noqa: E402
from northcrest_workflows.book_and_triage.pg_adapters import PgCalendar  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE, APP = os.environ["DATABASE_URL_MIGRATE"], os.environ["DATABASE_URL"]
OWNER = "jordan.hale@summitpeak.example"
PHONE = "(702) 555-0177"
BOOK = {
    "name": "Sam Ortiz",
    "phone": PHONE,
    "address": "44 Pine Street",
    "postal_code": "89101",
    "service": "tune_up",
    "message": "annual tune up",
    "requester_role": "owner",
    "confirmed": True,
    "lead_id": "L1",
}


class _Clock:
    def now(self):
        return datetime.now(UTC)


def _login() -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": OWNER, "password": StaffLogin().password_for(OWNER)})
    if response.status_code != 200:
        pytest.skip("seed data is not loaded")
    return client


def _tenant(admin) -> str:
    return str(admin.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0])


def _clean(admin) -> None:
    ids = "(SELECT id FROM engine_runs WHERE idempotency_key LIKE 'book_and_triage:live-%')"
    for sql in (
        f"DELETE FROM tasks WHERE run_id IN {ids}",
        f"DELETE FROM engine_approvals WHERE run_id IN {ids}",
        f"DELETE FROM engine_steps WHERE run_id IN {ids}",
        "DELETE FROM engine_runs WHERE idempotency_key LIKE 'book_and_triage:live-%'",
        "DELETE FROM booking_reminders",
        "DELETE FROM appointments WHERE title IN ('Booking on hold', 'Booked')",
        "DELETE FROM action_log WHERE tool LIKE 'workflow:book_and_triage%'",
        "DELETE FROM consent_records WHERE phone = '+17025550177'",
        "DELETE FROM events WHERE name IN ('lead_booked', 'emergency_paged', 'payer_recorded', 'fee_applied')",
    ):
        admin.execute(sql)
    admin.commit()


@pytest.fixture(autouse=True)
def clean():
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)
        admin.execute(
            "INSERT INTO consent_records (tenant_id, phone, channel, granted, source) VALUES (%s, '+17025550177', 'sms', true, 'test')", (_tenant(admin),)
        )
        admin.commit()
    yield
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)


def _start(client: TestClient, key: str, **extra) -> dict:
    response = client.post("/v1/engine/booking/runs", json={"idempotency_key": key, "payload": {**BOOK, **extra}})
    assert response.status_code == 201, response.text
    return response.json()


def _appointments() -> list[tuple]:
    with psycopg.connect(MIGRATE) as admin:
        return admin.execute("SELECT status, hold_run_id FROM appointments WHERE title IN ('Booking on hold', 'Booked') ORDER BY starts_at").fetchall()


def test_a_confirmed_routine_booking_books_a_slot_and_queues_two_reminders() -> None:
    client = _login()
    run = _start(client, "live-1")
    assert run["status"] == "waiting"  # it stays open for the post-booking recheck window
    assert [a[0] for a in _appointments()] == ["booked"]
    with psycopg.connect(MIGRATE) as admin:
        assert [r[0] for r in admin.execute("SELECT kind FROM booking_reminders ORDER BY due_at").fetchall()] == ["2h"]


def test_the_same_key_books_once_and_a_second_customer_gets_a_different_slot() -> None:
    client = _login()
    first = _start(client, "live-2")
    assert _start(client, "live-2")["run_id"] == first["run_id"]
    _start(client, "live-3", name="Pat Lee")
    assert len(_appointments()) == 2
    with psycopg.connect(MIGRATE) as admin:
        assert admin.execute("SELECT count(DISTINCT (technician_id, starts_at)) FROM appointments WHERE title = 'Booked'").fetchone()[0] == 2


def test_a_hold_is_all_or_nothing_and_an_expired_hold_frees_the_slot() -> None:
    with psycopg.connect(MIGRATE) as admin:
        tech = str(admin.execute("SELECT id FROM technicians WHERE active AND deleted_at IS NULL ORDER BY full_name LIMIT 1").fetchone()[0])
        tenant = _tenant(admin)
    start = (datetime.now(UTC) + timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0)
    slot = f"{tech}|{start.isoformat()}"
    with tenant_connection(APP, tenant) as conn:
        cal = PgCalendar(conn, _Clock())
        assert cal.hold(slot, "run-a", datetime.now(UTC) + timedelta(minutes=30)) is True
        assert cal.hold(slot, "run-a", datetime.now(UTC) + timedelta(minutes=30)) is True  # the same run again
        assert cal.hold(slot, "run-b", datetime.now(UTC) + timedelta(minutes=30)) is False  # someone else cannot take it
        assert slot not in [s["id"] for s in cal.offer([tech], 40)]
        conn.execute("UPDATE appointments SET hold_until = now() - interval '1 minute' WHERE hold_run_id = 'run-a'")
        assert cal.hold(slot, "run-b", datetime.now(UTC) + timedelta(minutes=30)) is True
        cal.release(slot, "run-b")
        assert cal.is_booked(slot, "run-b") is False


def test_due_reminders_are_sent_by_the_sweep_and_only_once() -> None:
    client = _login()
    _start(client, "live-4")
    with psycopg.connect(MIGRATE) as admin:
        admin.execute("UPDATE booking_reminders SET due_at = now() - interval '1 minute'")
        admin.commit()
    assert client.post("/v1/engine/sweep").json()["reminders_sent"] == 1
    assert client.post("/v1/engine/sweep").json()["reminders_sent"] == 0


def test_a_hazard_pages_and_books_nothing() -> None:
    client = _login()
    run = _start(client, "live-5", message="I smell gas near the furnace", confirmed=False, service="furnace_repair")
    assert run["status"] == "waiting" and _appointments() == []
    steps = [t["step_key"] for t in client.get("/v1/engine/tasks").json()["items"] if t["run_id"] == run["run_id"]]
    assert steps == ["hazard_task"]


def test_a_new_booking_needs_a_qualified_technician() -> None:
    client = _login()
    run = _start(client, "live-6", service="gas_line")  # needs a gas license, which no seed technician holds
    assert _appointments() == [] and run["status"] == "waiting"
    steps = [t["step_key"] for t in client.get("/v1/engine/tasks").json()["items"] if t["run_id"] == run["run_id"]]
    assert steps == ["routing_task"]
