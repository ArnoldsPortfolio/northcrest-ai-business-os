"""Listen preference HTTP. The tenant is the session, and another tenant cannot see the row."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ["OPENAI_API_KEY"] = ""
os.environ["ELEVENLABS_API_KEY"] = ""

from northcrest_api.main import app  # noqa: E402
from northcrest_db.platform_admin import PlatformAdminAccount  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TECHNICIAN = "riley.brooks@summitpeak.example"
ADMIN = PlatformAdminAccount.EMAIL
OTHER = "taylor.ortiz@redmesa.example"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> TestClient:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def _user_id(email: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id::text AS id FROM users WHERE email = %s", (email,)).fetchone()
    return row["id"]


def test_preference_defaults_off_and_stays_on_the_session_tenant(client: TestClient) -> None:
    _login(client, OWNER)
    reset = client.put("/v1/assistant/listen", json={"auto_activate": False})
    assert reset.status_code == 200, reset.text
    assert reset.json() == {"auto_activate": False}
    assert client.get("/v1/assistant/listen").json() == {"auto_activate": False}
    saved = client.put(
        "/v1/assistant/listen",
        json={"auto_activate": True, "tenant_id": "00000000-0000-0000-0000-000000000099"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json() == {"auto_activate": True}
    assert client.get("/v1/assistant/listen").json()["auto_activate"] is True
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT t.slug, p.user_id::text AS user_id, p.auto_activate
            FROM assistant_listen_preferences p
            JOIN tenants t ON t.id = p.tenant_id
            WHERE p.user_id = %s
            """,
            (_user_id(OWNER),),
        ).fetchone()
    assert row["slug"] == "summit-peak"
    assert row["auto_activate"] is True
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        red = conn.execute("SELECT id FROM tenants WHERE slug = 'red-mesa'").fetchone()
    from northcrest_db.session import tenant_connection

    with tenant_connection(APP, str(red["id"])) as conn:
        visible = conn.execute("SELECT user_id FROM assistant_listen_preferences").fetchall()
    assert visible == []


def test_dispatcher_has_a_separate_preference_and_other_roles_are_refused(client: TestClient) -> None:
    _login(client, DISPATCHER)
    assert client.put("/v1/assistant/listen", json={"auto_activate": True}).status_code == 200
    assert client.get("/v1/assistant/listen").json()["auto_activate"] is True
    technician = TestClient(app)
    _login(technician, TECHNICIAN)
    assert technician.get("/v1/assistant/listen").status_code == 403
    assert technician.put("/v1/assistant/listen", json={"auto_activate": True}).status_code == 403
    admin = TestClient(app)
    _login(admin, ADMIN)
    assert admin.get("/v1/assistant/listen").status_code == 403
    other = TestClient(app)
    _login(other, OTHER)
    assert other.get("/v1/assistant/listen").json()["auto_activate"] is False


def test_listen_preference_forces_row_level_security() -> None:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT relrowsecurity, relforcerowsecurity
            FROM pg_class
            WHERE relname = 'assistant_listen_preferences'
            """
        ).fetchone()
    assert row["relrowsecurity"] is True
    assert row["relforcerowsecurity"] is True
