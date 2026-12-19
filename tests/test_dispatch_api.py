"""Dispatch calendar HTTP. Tenant id stays on the session."""

import os
from datetime import datetime, timezone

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
from northcrest_db.platform_admin import PlatformAdminAccount  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
RED_TENANT = "00000000-0000-0000-0000-000000000099"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> TestClient:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def _summit() -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def test_defaults_list_every_tab(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    tabs = client.get("/v1/dispatch/tabs")
    assert tabs.status_code == 200
    assert tabs.json() == {"tabs": ["jobs", "meetings", "goals", "personal", "all"], "default_tab": "jobs"}


def test_owner_saves_tab_order_without_wiping_other_settings(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    saved = client.put(
        "/v1/dispatch/tabs",
        json={"tabs": ["goals", "meetings"], "default_tab": "goals", "tenant_id": RED_TENANT},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["tabs"] == ["goals", "meetings"]
    assert saved.json()["default_tab"] == "goals"
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT config FROM tenants WHERE slug = 'summit-peak'").fetchone()
    assert row["config"]["quiet_hours"]["start"] == "21:00"
    assert row["config"]["dispatch_calendar"]["tabs"] == ["goals", "meetings"]
    restored = client.put("/v1/dispatch/tabs", json={"tabs": ["jobs", "meetings", "goals", "personal", "all"], "default_tab": "jobs"})
    assert restored.status_code == 200


def test_technician_and_platform_admin_cannot_change_the_layout(client: TestClient) -> None:
    _login(client, "riley.brooks@summitpeak.example")
    refused = client.put("/v1/dispatch/tabs", json={"tabs": ["jobs"], "default_tab": "jobs"})
    assert refused.status_code == 403
    client = TestClient(app)
    _login(client, PlatformAdminAccount.EMAIL)
    refused = client.post(
        "/v1/dispatch/meetings",
        json={
            "title": "Should not land",
            "starts_at": "2026-06-02T17:00:00+00:00",
            "ends_at": "2026-06-02T18:00:00+00:00",
        },
    )
    assert refused.status_code == 403


def test_technician_sees_only_linked_jobs(client: TestClient) -> None:
    summit = _summit()
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        riley = conn.execute(
            """
            SELECT u.id AS user_id, t.id AS technician_id
            FROM users u
            JOIN technicians t ON t.user_id = u.id
            WHERE u.email = 'riley.brooks@summitpeak.example'
            """
        ).fetchone()
        quinn = conn.execute(
            "SELECT id FROM technicians WHERE full_name = 'Quinn Alvarez' AND tenant_id = %s",
            (summit,),
        ).fetchone()
    assert riley is not None
    assert quinn is not None
    start = datetime(2026, 6, 2, 17, tzinfo=timezone.utc)
    end = datetime(2026, 6, 2, 18, tzinfo=timezone.utc)
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute("DELETE FROM appointments WHERE title IN ('Riley June visit', 'Quinn June visit')")
    with tenant_connection(APP, summit) as conn:
        conn.execute(
            """
            INSERT INTO appointments (tenant_id, technician_id, starts_at, ends_at, status, title)
            VALUES (app_tenant(), %(tech)s, %(start)s, %(end)s, 'booked', %(title)s)
            """,
            {"tech": riley["technician_id"], "start": start, "end": end, "title": "Riley June visit"},
        )
        conn.execute(
            """
            INSERT INTO appointments (tenant_id, technician_id, starts_at, ends_at, status, title)
            VALUES (app_tenant(), %(tech)s, %(start)s, %(end)s, 'booked', 'Quinn June visit')
            """,
            {"tech": quinn["id"], "start": start, "end": end},
        )
    _login(client, "riley.brooks@summitpeak.example")
    own = client.get("/v1/dispatch/calendar", params={"anchor": "2026-06-02", "view": "day"})
    assert own.status_code == 200, own.text
    names = {row["technician_name"] for row in own.json()["jobs"]}
    assert names == {"Riley Brooks"}
    assert own.json()["can_manage"] is False
    client = TestClient(app)
    _login(client, "jordan.hale@summitpeak.example")
    company = client.get("/v1/dispatch/calendar", params={"anchor": "2026-06-02", "view": "day"})
    company_names = {row["technician_name"] for row in company.json()["jobs"]}
    assert company_names == {"Riley Brooks", "Quinn Alvarez"}


def test_dispatcher_creates_and_edits_a_meeting_on_the_session_tenant(client: TestClient) -> None:
    _login(client, "casey.nguyen@summitpeak.example")
    created = client.post(
        "/v1/dispatch/meetings",
        json={
            "title": "Parts review",
            "location": "Shop office",
            "notes": "Check the van stock.",
            "starts_at": "2026-06-03T15:00:00Z",
            "ends_at": "2026-06-03T15:30:00Z",
            "tenant_id": RED_TENANT,
        },
    )
    assert created.status_code == 200, created.text
    meeting_id = created.json()["id"]
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT t.slug
            FROM team_meetings m
            JOIN tenants t ON t.id = m.tenant_id
            WHERE m.id = %s
            """,
            (meeting_id,),
        ).fetchone()
    assert row["slug"] == "summit-peak"
    edited = client.patch(
        f"/v1/dispatch/meetings/{meeting_id}",
        json={
            "title": "Parts review",
            "location": "Bay 2",
            "notes": "Check the van stock.",
            "starts_at": "2026-06-03T15:00:00Z",
            "ends_at": "2026-06-03T16:00:00Z",
        },
    )
    assert edited.status_code == 200
    assert edited.json()["location"] == "Bay 2"
    board = client.get("/v1/dispatch/calendar", params={"anchor": "2026-06-03", "view": "day"})
    assert any(item["title"] == "Parts review" for item in board.json()["meetings"])
    with tenant_connection(APP, _red()) as conn:
        visible = conn.execute("SELECT id FROM team_meetings WHERE title = 'Parts review'").fetchall()
    assert visible == []


def test_meeting_that_ends_too_soon_is_rejected(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    refused = client.post(
        "/v1/dispatch/meetings",
        json={"title": "Nope", "starts_at": "2026-06-03T15:00:00Z", "ends_at": "2026-06-03T15:00:00Z"},
    )
    assert refused.status_code == 400


def test_owner_creates_and_updates_a_quarterly_goal(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    created = client.post(
        "/v1/dispatch/goals",
        json={
            "title": "First-visit fix rate",
            "detail": "Leave the customer's home working.",
            "year": 2026,
            "quarter": 2,
            "status": "planned",
            "progress": 10,
            "tenant_id": RED_TENANT,
        },
    )
    assert created.status_code == 200, created.text
    goal_id = created.json()["id"]
    updated = client.patch(
        f"/v1/dispatch/goals/{goal_id}",
        json={
            "title": "First-visit fix rate",
            "detail": "Leave the customer's home working.",
            "year": 2026,
            "quarter": 2,
            "status": "on_track",
            "progress": 55,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["progress"] == 55
    board = client.get("/v1/dispatch/calendar", params={"anchor": "2026-04-15", "view": "month"})
    assert any(item["title"] == "First-visit fix rate" for item in board.json()["goals"])
    missed = client.get("/v1/dispatch/calendar", params={"anchor": "2026-08-15", "view": "month"})
    assert all(item["title"] != "First-visit fix rate" for item in missed.json()["goals"])
    _login_client = TestClient(app)
    _login(_login_client, "riley.brooks@summitpeak.example")
    refused = _login_client.patch(
        f"/v1/dispatch/goals/{goal_id}",
        json={"title": "First-visit fix rate", "year": 2026, "quarter": 2, "status": "done", "progress": 100},
    )
    assert refused.status_code == 403


def test_calendar_requires_a_session(client: TestClient) -> None:
    assert client.get("/v1/dispatch/calendar", params={"anchor": "2026-12-13", "view": "day"}).status_code == 401


def _red() -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = 'red-mesa'").fetchone()
    return str(row["id"])


def test_a_meeting_keeps_its_category_until_it_is_changed(client: TestClient) -> None:
    _login(client, "casey.nguyen@summitpeak.example")
    body = {"title": "Call Dana", "starts_at": "2026-06-04T15:00:00Z", "ends_at": "2026-06-04T15:30:00Z", "category": "Call"}
    created = client.post("/v1/dispatch/meetings", json=body)
    assert created.status_code == 200 and created.json()["category"] == "Call"
    meeting_id = created.json()["id"]
    # A drag sends no category. The entry keeps the one it had.
    moved = client.patch(
        f"/v1/dispatch/meetings/{meeting_id}",
        json={**{k: v for k, v in body.items() if k != "category"}, "starts_at": "2026-06-05T15:00:00Z", "ends_at": "2026-06-05T15:30:00Z"},
    )
    assert moved.status_code == 200 and moved.json()["category"] == "Call"
    changed = client.patch(f"/v1/dispatch/meetings/{meeting_id}", json={**body, "category": "Site visit"})
    assert changed.json()["category"] == "Site visit"
    assert client.post("/v1/dispatch/meetings", json={**body, "category": "x" * 80}).status_code == 400
