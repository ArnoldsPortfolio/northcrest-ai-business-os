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
DAY = {"anchor": "2031-03-12", "view": "week"}


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text


def _board(client: TestClient) -> dict:
    return client.get("/v1/dispatch/calendar", params=DAY).json()


@pytest.fixture(autouse=True)
def _clean():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM appointments WHERE title LIKE 'Entry test%'")
        conn.execute("DELETE FROM team_meetings WHERE title LIKE 'Entry test%'")
        conn.execute("DELETE FROM quarterly_goals WHERE title LIKE 'Entry test%'")
        conn.execute("DELETE FROM tasks WHERE title LIKE 'Entry test%'")


def test_a_meeting_can_be_moved_then_deleted(client: TestClient) -> None:
    _login(client, OWNER)
    made = client.post(
        "/v1/dispatch/meetings",
        json={"title": "Entry test meeting", "starts_at": "2031-03-12T17:00:00Z", "ends_at": "2031-03-12T18:00:00Z"},
    )
    assert made.status_code == 200, made.text
    meeting_id = made.json()["id"]
    moved = client.patch(
        f"/v1/dispatch/meetings/{meeting_id}",
        json={"title": "Entry test meeting", "starts_at": "2031-03-13T17:00:00Z", "ends_at": "2031-03-13T18:00:00Z"},
    )
    assert moved.status_code == 200 and moved.json()["starts_at"].startswith("2031-03-13")
    assert client.delete(f"/v1/dispatch/meetings/{meeting_id}").json() == {"id": meeting_id, "deleted": True}
    assert all(item["id"] != meeting_id for item in _board(client)["meetings"])
    assert client.delete(f"/v1/dispatch/meetings/{meeting_id}").status_code == 404


def test_a_goal_can_be_deleted(client: TestClient) -> None:
    _login(client, OWNER)
    goal = client.post("/v1/dispatch/goals", json={"title": "Entry test goal", "year": 2031, "quarter": 1}).json()
    assert client.delete(f"/v1/dispatch/goals/{goal['id']}").status_code == 200
    assert all(item["id"] != goal["id"] for item in _board(client)["goals"])


def test_a_task_is_added_moved_and_deleted(client: TestClient) -> None:
    _login(client, OWNER)
    made = client.post("/v1/dispatch/tasks", json={"title": "Entry test task", "due_at": "2031-03-12T17:00:00Z"})
    assert made.status_code == 200, made.text
    task_id = made.json()["id"]
    assert client.post("/v1/dispatch/tasks", json={"title": "  "}).status_code == 400
    moved = client.patch(f"/v1/dispatch/tasks/{task_id}", json={"title": "Entry test task", "due_at": "2031-03-14T17:00:00Z"})
    assert moved.json()["due_at"].startswith("2031-03-14")
    assert any(item["id"] == task_id for item in _board(client)["tasks"])
    assert client.delete(f"/v1/dispatch/tasks/{task_id}").status_code == 200
    assert all(item["id"] != task_id for item in _board(client)["tasks"])


def _visit(starts: str, ends: str, technician: str) -> str:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT tenant_id FROM users WHERE email = %s", (OWNER,)).fetchone()[0]
        return str(
            conn.execute(
                "INSERT INTO appointments (tenant_id, technician_id, starts_at, ends_at, status, title) "
                "VALUES (%s, %s, %s, %s, 'booked', 'Entry test visit') RETURNING id",
                (tenant, technician, starts, ends),
            ).fetchone()[0]
        )


def test_a_visit_moves_but_never_onto_another_visit_and_can_be_cancelled(client: TestClient) -> None:
    with psycopg.connect(MIGRATE) as conn:
        tech = str(conn.execute("SELECT id FROM technicians WHERE deleted_at IS NULL ORDER BY id LIMIT 1").fetchone()[0])
    first = _visit("2031-03-12T17:00:00Z", "2031-03-12T18:00:00Z", tech)
    second = _visit("2031-03-12T19:00:00Z", "2031-03-12T20:00:00Z", tech)
    _login(client, OWNER)
    clash = client.post(f"/v1/dispatch/jobs/{first}/move", json={"starts_at": "2031-03-12T19:30:00Z", "ends_at": "2031-03-12T20:30:00Z"})
    assert clash.status_code == 400 and "overlaps" in clash.json()["detail"]
    backwards = client.post(f"/v1/dispatch/jobs/{first}/move", json={"starts_at": "2031-03-12T19:00:00Z", "ends_at": "2031-03-12T18:00:00Z"})
    assert backwards.status_code == 400
    ok = client.post(f"/v1/dispatch/jobs/{first}/move", json={"starts_at": "2031-03-13T17:00:00Z", "ends_at": "2031-03-13T18:00:00Z"})
    assert ok.status_code == 200, ok.text
    assert client.post(f"/v1/dispatch/jobs/{second}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/v1/dispatch/jobs/{second}/cancel").status_code == 404
    assert all(item["id"] != second for item in _board(client)["jobs"])


def test_a_technician_cannot_change_the_calendar(client: TestClient) -> None:
    _login(client, "riley.brooks@summitpeak.example")
    assert client.post("/v1/dispatch/tasks", json={"title": "Entry test nope"}).status_code == 403
    assert client.delete("/v1/dispatch/meetings/00000000-0000-0000-0000-000000000000").status_code == 403


def test_personal_entries_are_private_to_their_owner(client: TestClient) -> None:
    _login(client, OWNER)
    made = client.post(
        "/v1/dispatch/meetings",
        json={"title": "Entry test personal", "starts_at": "2031-03-12T17:00:00Z", "ends_at": "2031-03-12T18:00:00Z", "calendar": "personal"},
    )
    assert made.status_code == 200 and made.json()["calendar"] == "personal"
    moved = client.patch(
        f"/v1/dispatch/meetings/{made.json()['id']}",
        json={"title": "Entry test personal", "starts_at": "2031-03-12T18:00:00Z", "ends_at": "2031-03-12T19:00:00Z"},
    )
    assert moved.json()["calendar"] == "personal"
    mine = [item for item in _board(client)["meetings"] if item["title"] == "Entry test personal"]
    assert mine and mine[0]["calendar"] == "personal"
    other = TestClient(app)
    _login(other, "riley.brooks@summitpeak.example")
    assert all(item["title"] != "Entry test personal" for item in _board(other)["meetings"])
