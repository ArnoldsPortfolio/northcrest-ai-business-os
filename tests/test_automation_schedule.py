"""Owner automation schedule, send window, appointment reminders, SMS cap, assistant tool, and tenant isolation."""

import json
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_assistant import briefing_schedule
from northcrest_assistant.tool_loop import ScriptedToolTokens, ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools
from northcrest_core.automation import AutomationRejected, defaults, merge, validate
from northcrest_core.reminder_schedule import due_offsets
from northcrest_core.send_window import SendWindow, decide
from northcrest_db.session import tenant_connection
from northcrest_worker import briefings, reminders
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_WORKER", "postgresql://northcrest_worker:northcrest_worker@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
WORKER = os.environ["DATABASE_URL_WORKER"]
A_OWNER = "jordan.hale@summitpeak.example"
A_DISPATCH = "casey.nguyen@summitpeak.example"
B_OWNER = "taylor.ortiz@redmesa.example"
ZONE = "America/Los_Angeles"


class _Sms:
    name = "mock"

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, to: str, body: str, from_number: str) -> dict:
        self.sent.append((to, body))
        return {"provider_id": f"mock-{uuid4()}", "status": "sent"}


class _Store:
    def __init__(self) -> None:
        self.settings = defaults()

    def load(self):
        return self.settings

    def save(self, settings):
        self.settings = settings
        return settings


def _login(email: str) -> TestClient:
    client = TestClient(app)
    password = StaffLogin().password_for(email)
    response = client.post("/v1/session/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return client


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _reset_settings() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM appointment_reminders")
        conn.execute(
            """
            UPDATE tenant_automation_settings SET
              timezone = 'America/Los_Angeles',
              morning_briefing_hour = 6,
              evening_briefing_hour = 17,
              briefings_enabled = true,
              appointment_reminders_enabled = true,
              appointment_reminder_offsets_hours = ARRAY[24, 2],
              send_window_start_hour = 9,
              send_window_end_hour = 19
            """
        )
        conn.execute("UPDATE tenants SET timezone = 'America/Los_Angeles'")
        conn.execute("DELETE FROM pilot_outbound_usage WHERE channel = 'sms'")
        conn.execute("DELETE FROM appointments WHERE title LIKE 'Reminder test%'")
        conn.execute("DELETE FROM contacts WHERE full_name LIKE 'Reminder test%'")
        conn.execute("DELETE FROM consent_records WHERE evidence = 'reminder-test'")


@pytest.fixture(autouse=True)
def _clean():
    _reset_settings()
    yield
    _reset_settings()


def test_default_preset_is_24_and_2_with_a_9_to_19_window() -> None:
    row = defaults()
    assert row.appointment_reminder_offsets_hours == (24, 2)
    assert row.send_window_start_hour == 9
    assert row.send_window_end_hour == 19
    owner = _login(A_OWNER)
    body = owner.get("/v1/automation/settings").json()
    assert body["appointment_reminder_offsets_hours"] == [24, 2]
    assert body["send_window_start_hour"] == 9
    assert body["send_window_end_hour"] == 19
    assert body["timezone"] == ZONE


def test_quiet_hours_block_before_9_and_after_7_and_name_the_next_window() -> None:
    window = SendWindow()
    before = decide(datetime(2026, 12, 17, 16, 0, tzinfo=timezone.utc), ZONE, window)  # 8:00 local
    assert before.allowed is False
    assert before.send_at == datetime(2026, 12, 17, 17, 0, tzinfo=timezone.utc)
    after = decide(datetime(2026, 12, 18, 3, 0, tzinfo=timezone.utc), ZONE, window)  # 19:00 local
    assert after.allowed is False
    assert after.send_at == datetime(2026, 12, 18, 17, 0, tzinfo=timezone.utc)
    open_now = decide(datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc), ZONE, window)  # 10:00 local
    assert open_now.allowed is True


def test_custom_briefing_hours_and_disabled_briefings() -> None:
    zone = ZONE
    at_seven = datetime(2026, 12, 17, 15, 0, tzinfo=timezone.utc)  # 7:00 local
    assert briefing_schedule.due(at_seven, zone)[0] == "morning"
    assert briefing_schedule.due(at_seven, zone, morning_hour=8, evening_hour=18) is None
    at_eight = datetime(2026, 12, 17, 16, 0, tzinfo=timezone.utc)  # 8:00 local
    assert briefing_schedule.due(at_eight, zone, morning_hour=8, evening_hour=18)[0] == "morning"
    assert briefing_schedule.due(at_eight, zone, enabled=False) is None
    owner = _login(A_OWNER)
    saved = owner.put("/v1/automation/settings", json={"morning_briefing_hour": 8, "evening_briefing_hour": 18})
    assert saved.status_code == 200, saved.text
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO tenant_automation_settings (tenant_id, timezone, morning_briefing_hour, evening_briefing_hour)
            SELECT id, timezone, 8, 18 FROM tenants WHERE deleted_at IS NULL
            ON CONFLICT (tenant_id) DO UPDATE SET morning_briefing_hour = 8, evening_briefing_hour = 18
            """
        )
        conn.execute("DELETE FROM briefings")
    try:
        assert briefings.run_once(WORKER, at_seven) == 0
        assert briefings.run_once(WORKER, at_eight) >= 1
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("DELETE FROM briefings")


def test_owner_can_update_and_dispatcher_cannot() -> None:
    owner = _login(A_OWNER)
    saved = owner.put(
        "/v1/automation/settings",
        json={"appointment_reminder_offsets_hours": [48, 24, 2], "send_window_start_hour": 10, "send_window_end_hour": 18},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["appointment_reminder_offsets_hours"] == [48, 24, 2]
    assert owner.put("/v1/automation/settings", json={"send_window_start_hour": 19, "send_window_end_hour": 9}).status_code == 400
    assert _login(A_DISPATCH).get("/v1/automation/settings").status_code == 403
    stolen = owner.put("/v1/automation/settings", json={"timezone": "America/Denver", "tenant_id": str(uuid4())})
    assert stolen.status_code == 200
    assert stolen.json()["timezone"] == "America/Denver"


def test_invalid_timezone_and_offsets_are_rejected() -> None:
    with pytest.raises(AutomationRejected):
        validate({**defaults().as_dict(), "timezone": "Mars/Base"})
    with pytest.raises(AutomationRejected):
        merge(defaults(), {"appointment_reminder_offsets_hours": [24, 2, 1, 4, 8]})


def test_due_offsets_wait_until_the_configured_hour() -> None:
    start = datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)
    now = start - timedelta(hours=25)
    assert due_offsets(now, start, (24, 2), set()) == []
    assert due_offsets(start - timedelta(hours=24), start, (24, 2), set()) == [24]
    assert due_offsets(start - timedelta(hours=2), start, (24, 2), {24}) == [2]


def test_reminders_send_once_inside_the_window_and_hold_outside_it() -> None:
    appointment_id, phone = _booked_visit(hours_ahead=24)
    sender = _Sms()
    start = datetime(2028, 6, 16, 15, 0, tzinfo=timezone.utc)  # 8:00 local PDT
    _set_start(appointment_id, start)
    held_at = start - timedelta(hours=24)  # 8:00 local the day before, window closed
    assert reminders.run_once(WORKER, held_at, sender) == 0
    assert sender.sent == []
    opened = datetime(2028, 6, 15, 16, 0, tzinfo=timezone.utc)  # 9:00 local
    assert reminders.run_once(WORKER, opened, sender) == 1
    assert len(sender.sent) == 1 and sender.sent[0][0] == phone
    assert reminders.run_once(WORKER, opened, sender) == 0
    assert len(sender.sent) == 1
    two_hours = start - timedelta(hours=2)  # 6:00 local, window closed and visit still ahead
    assert reminders.run_once(WORKER, two_hours, sender) == 0
    morning = datetime(2028, 6, 16, 16, 0, tzinfo=timezone.utc)  # 9:00 local, visit already started
    assert reminders.run_once(WORKER, morning, sender) == 0
    assert len(sender.sent) == 1
    noon_id, noon_phone = _booked_visit(hours_ahead=24, name="Reminder test Morgan", phone="3035550173", tech_index=1)
    noon = datetime(2028, 6, 16, 19, 0, tzinfo=timezone.utc)  # 12:00 local
    _set_start(noon_id, noon)
    assert reminders.run_once(WORKER, noon - timedelta(hours=24), sender) == 1
    assert reminders.run_once(WORKER, noon - timedelta(hours=2), sender) == 1
    assert sender.sent[-1][0] == noon_phone
    assert len(sender.sent) == 3


def test_sms_cap_stops_a_second_reminder(monkeypatch) -> None:
    monkeypatch.setenv("PILOT_MONTHLY_SMS_LIMIT", "1")
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            UPDATE tenant_entitlements SET plan_tier = 'pilot'
            WHERE tenant_id = (SELECT id FROM tenants WHERE slug = 'summit-peak')
            """
        )
    try:
        first, _ = _booked_visit(hours_ahead=24, name="Reminder test Pat", phone="3035550171", tech_index=0)
        second, _ = _booked_visit(hours_ahead=24, name="Reminder test Quinn", phone="3035550172", tech_index=1)
        start = datetime(2028, 6, 16, 17, 0, tzinfo=timezone.utc)  # 10:00 local PDT, window open
        _set_start(first, start)
        _set_start(second, start)
        sender = _Sms()
        sent = reminders.run_once(WORKER, start - timedelta(hours=24), sender)
        assert sent == 1
        assert len(sender.sent) == 1
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute(
                """
                UPDATE tenant_entitlements SET plan_tier = 'tier_3'
                WHERE tenant_id = (SELECT id FROM tenants WHERE slug = 'summit-peak')
                """
            )


def test_assistant_tool_updates_the_company_rule() -> None:
    store = _Store()
    tokens = ScriptedToolTokens(
        [
            (
                {
                    "id": "a",
                    "name": "update_automation_schedule",
                    "arguments": json.dumps({"appointment_reminder_offsets_hours": [24, 2], "morning_briefing_hour": 8}),
                },
            ),
            ("Saved.",),
        ]
    )
    writers = build_write_tools(None, None, None, "u", automation=store)
    loop = ToolLoop(ToolRunner(object(), object()), tokens, writers, None, "owner")  # type: ignore[arg-type]
    list(loop.run([]))
    assert store.settings.morning_briefing_hour == 8
    assert store.settings.appointment_reminder_offsets_hours == (24, 2)
    owner = _login(A_OWNER)
    owner.put("/v1/automation/settings", json={"morning_briefing_hour": 8})
    assert owner.get("/v1/automation/settings").json()["morning_briefing_hour"] == 8


def test_tenant_a_cannot_read_tenant_b_settings() -> None:
    b = _login(B_OWNER)
    assert b.put("/v1/automation/settings", json={"morning_briefing_hour": 7}).status_code == 200
    a = _login(A_OWNER)
    assert a.get("/v1/automation/settings").json()["morning_briefing_hour"] == 6
    summit = _tenant("summit-peak")
    red = _tenant("red-mesa")
    with tenant_connection(APP, summit) as conn:
        seen = conn.execute("SELECT morning_briefing_hour FROM tenant_automation_settings WHERE tenant_id = %s", (red,)).fetchall()
        stolen = conn.execute(
            "UPDATE tenant_automation_settings SET morning_briefing_hour = 11 WHERE tenant_id = %s",
            (red,),
        ).rowcount
    assert seen == []
    assert stolen == 0
    with tenant_connection(APP, red) as conn:
        own = conn.execute("SELECT morning_briefing_hour FROM tenant_automation_settings WHERE tenant_id = app_tenant()").fetchone()
    assert own["morning_briefing_hour"] == 7


def _booked_visit(hours_ahead: int, name: str = "Reminder test Riley", phone: str = "3035550170", tech_index: int = 0) -> tuple[str, str]:
    tenant = _tenant("summit-peak")
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant,))
        techs = conn.execute("SELECT id FROM technicians WHERE tenant_id = %s ORDER BY full_name", (tenant,)).fetchall()
        tech = techs[tech_index]
        contact = conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, phone, email)
            VALUES (%s, %s, %s, %s) RETURNING id
            """,
            (tenant, name, phone, f"{phone}@example.test"),
        ).fetchone()
        start = datetime.now(timezone.utc) + timedelta(hours=hours_ahead)
        visit = conn.execute(
            """
            INSERT INTO appointments (tenant_id, contact_id, technician_id, starts_at, ends_at, status, title)
            VALUES (%s, %s, %s, %s, %s, 'booked', %s) RETURNING id
            """,
            (tenant, contact["id"], tech["id"], start, start + timedelta(hours=1), f"Reminder test {name}"),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO consent_records (tenant_id, phone, channel, granted, source, evidence)
            VALUES (%s, %s, 'sms', true, 'test', 'reminder-test')
            """,
            (tenant, f"+1{phone}" if len(phone) == 10 else f"+{phone}"),
        )
        conn.commit()
    digits = phone if phone.startswith("1") else f"1{phone}"
    return str(visit["id"]), digits


def _set_start(appointment_id: str, start: datetime) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            "UPDATE appointments SET starts_at = %s, ends_at = %s WHERE id = %s",
            (start, start + timedelta(hours=1), appointment_id),
        )
