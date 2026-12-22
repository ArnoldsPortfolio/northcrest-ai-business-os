"""Sales calendar HTTP. Same appointment rows as Dispatch. Tenant stays on the session."""

import os
from datetime import datetime, timedelta, timezone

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
TITLE = "Sales calendar shared visit"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str, password: str = "summit-peak-demo") -> TestClient:
    response = client.post("/v1/session/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return client


def _summit() -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _anchor() -> str:
    return "2027-03-15"


def _seed_visit() -> str:
    summit = _summit()
    start = datetime(2027, 3, 15, 17, tzinfo=timezone.utc)
    end = start + timedelta(hours=2)
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute("DELETE FROM appointments WHERE title = %s", (TITLE,))
        tech = conn.execute(
            "SELECT id FROM technicians WHERE full_name = 'Riley Brooks' AND tenant_id = %s AND deleted_at IS NULL",
            (summit,),
        ).fetchone()
        contact = conn.execute(
            "SELECT id FROM contacts WHERE full_name = 'Morgan Ellis' AND tenant_id = %s AND deleted_at IS NULL",
            (summit,),
        ).fetchone()
    assert tech is not None and contact is not None
    with tenant_connection(APP, summit) as conn:
        row = conn.execute(
            """
            INSERT INTO appointments (tenant_id, contact_id, technician_id, starts_at, ends_at, status, title)
            VALUES (app_tenant(), %(contact)s, %(tech)s, %(start)s, %(end)s, 'booked', %(title)s)
            RETURNING id
            """,
            {"contact": contact["id"], "tech": tech["id"], "start": start, "end": end, "title": TITLE},
        ).fetchone()
    return str(row["id"])


def test_owner_sees_the_dispatch_visit_on_the_sales_calendar(client: TestClient) -> None:
    visit_id = _seed_visit()
    _login(client, "jordan.hale@summitpeak.example")
    params = {"anchor": _anchor(), "view": "week"}
    sales = client.get("/v1/sales/calendar", params=params)
    dispatch = client.get("/v1/dispatch/calendar", params=params)
    assert sales.status_code == 200, sales.text
    assert dispatch.status_code == 200, dispatch.text
    sales_ids = {row["id"] for row in sales.json()["appointments"]}
    dispatch_ids = {row["id"] for row in dispatch.json()["jobs"]}
    assert visit_id in sales_ids
    assert visit_id in dispatch_ids
    visit = next(row for row in sales.json()["appointments"] if row["id"] == visit_id)
    assert visit["contact_name"] == "Morgan Ellis"
    assert visit["technician_name"] == "Riley Brooks"
    assert visit["job_type"]
    assert sales.json()["timezone"]
    assert visit["lead_id"]


def test_dispatcher_can_read_the_sales_calendar(client: TestClient) -> None:
    _login(client, "casey.nguyen@summitpeak.example")
    response = client.get("/v1/sales/calendar", params={"anchor": _anchor(), "view": "day"})
    assert response.status_code == 200, response.text


def test_technician_cannot_open_the_sales_calendar(client: TestClient) -> None:
    _login(client, "riley.brooks@summitpeak.example")
    assert client.get("/v1/sales/calendar", params={"anchor": _anchor(), "view": "day"}).status_code == 403
    assert client.get("/v1/dispatch/calendar", params={"anchor": _anchor(), "view": "day"}).status_code == 200


def test_another_company_does_not_see_the_visit(client: TestClient) -> None:
    visit_id = _seed_visit()
    _login(client, "taylor.ortiz@redmesa.example")
    response = client.get("/v1/sales/calendar", params={"anchor": _anchor(), "view": "week"})
    assert response.status_code == 200, response.text
    assert visit_id not in {row["id"] for row in response.json()["appointments"]}


def test_sales_calendar_requires_a_session(client: TestClient) -> None:
    assert client.get("/v1/sales/calendar", params={"anchor": "2026-12-13", "view": "day"}).status_code == 401


def test_a_bad_sales_calendar_view_is_rejected(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    assert client.get("/v1/sales/calendar", params={"anchor": "2026-12-13", "view": "year"}).status_code == 400
