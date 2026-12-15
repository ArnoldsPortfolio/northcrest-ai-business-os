"""Setup routes stay on the session tenant."""

import os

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

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ.get("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
RED_TENANT = "00000000-0000-0000-0000-000000000099"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> TestClient:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _restore(tenant_id: str) -> None:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute(
            """
            UPDATE client_onboarding
            SET status = 'skipped', business_name = '', city = '', trade = '', offer_id = '', workflow_id = NULL
            WHERE tenant_id = %s
            """,
            (tenant_id,),
        )
        conn.execute(
            "UPDATE tenant_workflows SET deleted_at = now() WHERE tenant_id = %s AND name = %s AND deleted_at IS NULL",
            (tenant_id, "Answer and follow up with new leads"),
        )


def test_signed_out_setup_is_refused(client: TestClient) -> None:
    assert client.get("/v1/onboarding").status_code == 401


def test_dispatcher_cannot_finish_setup(client: TestClient) -> None:
    _tenant("summit-peak")
    _login(client, "casey.nguyen@summitpeak.example")
    response = client.post("/v1/onboarding/finish")
    assert response.status_code == 403
    assert "owner" in response.json()["detail"].lower()


def test_owner_finish_stays_on_the_session_tenant(client: TestClient) -> None:
    summit = _tenant("summit-peak")
    red = _tenant("red-mesa")
    _login(client, "jordan.hale@summitpeak.example")
    try:
        opened = client.post("/v1/onboarding/reopen")
        assert opened.status_code == 200, opened.text
        profile = client.put(
            "/v1/onboarding/profile",
            json={
                "business_name": "Summit Peak Home Services",
                "city": "Henderson",
                "trade": "climate",
                "tenant_id": RED_TENANT,
            },
        )
        assert profile.status_code == 200, profile.text
        assert profile.json()["profile"]["city"] == "Henderson"
        choice = client.put("/v1/onboarding/choice", json={"offer_id": "leads", "tenant_id": red})
        assert choice.status_code == 200, choice.text
        finished = client.post("/v1/onboarding/finish")
        assert finished.status_code == 200, finished.text
        body = finished.json()
        assert body["status"] == "completed"
        assert body["workflow_id"]
        assert "F1" not in str(body["offers"])
        again = client.post("/v1/onboarding/finish")
        assert again.status_code == 200
        assert again.json()["workflow_id"] == body["workflow_id"]
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            row = conn.execute(
                "SELECT tenant_id::text AS tenant_id FROM tenant_workflows WHERE id = %s",
                (body["workflow_id"],),
            ).fetchone()
            other = conn.execute(
                "SELECT city FROM client_onboarding WHERE tenant_id = %s",
                (red,),
            ).fetchone()
        assert row["tenant_id"] == summit
        assert other["city"] != "Henderson"
        with tenant_connection(APP, red) as conn:
            visible = conn.execute("SELECT city FROM client_onboarding").fetchall()
        assert all(item["city"] != "Henderson" for item in visible)
    finally:
        _restore(summit)
