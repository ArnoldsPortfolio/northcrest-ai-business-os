"""Personality HTTP. The tenant is the session. A body tenant id is ignored."""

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

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
KEY = "personal-assistant"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> TestClient:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def test_owner_saves_a_preset_on_the_session_tenant(client: TestClient) -> None:
    _login(client, OWNER)
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute("DELETE FROM agent_personalities WHERE agent_key = %s", (KEY,))
    loaded = client.get(f"/v1/assistant/agents/{KEY}/personality")
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["role_summary"] == "sharp chief of staff"
    saved = client.put(
        f"/v1/assistant/agents/{KEY}/personality",
        json={"preset": "warmer", "tenant_id": "00000000-0000-0000-0000-000000000099"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["energy"] == loaded.json()["energy"] + 1
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT t.slug, p.energy
            FROM agent_personalities p
            JOIN tenants t ON t.id = p.tenant_id
            WHERE p.agent_key = %s
            """,
            (KEY,),
        ).fetchone()
    assert row["slug"] == "summit-peak"
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        red = conn.execute("SELECT id FROM tenants WHERE slug = 'red-mesa'").fetchone()
    from northcrest_db.session import tenant_connection

    with tenant_connection(APP, str(red["id"])) as conn:
        visible = conn.execute("SELECT agent_key FROM agent_personalities").fetchall()
    assert visible == []


def test_dispatcher_can_read_and_cannot_tune(client: TestClient) -> None:
    _login(client, DISPATCHER)
    loaded = client.get(f"/v1/assistant/agents/{KEY}/personality")
    assert loaded.status_code == 200, loaded.text
    denied = client.put(f"/v1/assistant/agents/{KEY}/personality", json={"role_summary": "not the owner"})
    assert denied.status_code == 403
