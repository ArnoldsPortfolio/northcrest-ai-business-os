"""Module entitlements. Tenants can read their own flags. Only the platform admin can change them."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.session import tenant_connection
from northcrest_workflows.entitlements import require_enabled
from northcrest_workflows.errors import WorkflowRejected
from northcrest_workflows.modules import module_registry
from psycopg.errors import InsufficientPrivilege
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

APP = os.environ["DATABASE_URL"]
MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
PLATFORM = os.environ.get("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest")
PASSWORD = os.environ["DEMO_PASSWORD"]
TENANT_ROLES = (
    "jordan.hale@summitpeak.example",
    "casey.nguyen@summitpeak.example",
    "riley.brooks@summitpeak.example",
    "taylor.ortiz@redmesa.example",
)


def test_registry_covers_f2_through_f23_and_leaves_f1_out() -> None:
    keys = list(module_registry())
    assert keys == [f"F{number}" for number in range(2, 24)]
    assert module_registry()["F2"].port == "EmailPort"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_tenant_roles_cannot_toggle_and_the_app_role_cannot_write(client: TestClient) -> None:
    red = _tenant("red-mesa")
    for email in TENANT_ROLES:
        signed = TestClient(app)
        _login(signed, email)
        denied = signed.put(f"/v1/platform/workflow-modules/{red}/F8", json={"enabled": True})
        assert denied.status_code == 403, (email, denied.text)
    with psycopg.connect(APP) as conn:
        with pytest.raises(InsufficientPrivilege):
            conn.execute(
                "INSERT INTO tenant_workflow_modules (tenant_id, module_key, enabled) VALUES (%s, 'F8', true)",
                (red,),
            )


def test_platform_admin_toggles_any_tenant_and_a_disabled_module_does_not_run(client: TestClient) -> None:
    summit = _tenant("summit-peak")
    red = _tenant("red-mesa")
    owner = TestClient(app)
    other = TestClient(app)
    admin = TestClient(app)
    _login(owner, "jordan.hale@summitpeak.example")
    _login(other, "taylor.ortiz@redmesa.example")
    _login(admin, "devon.cho@northcrest.example")

    summit_flags = owner.get("/v1/workflows/modules")
    assert summit_flags.status_code == 200, summit_flags.text
    assert _flag(summit_flags.json()["items"], "F2") is True
    assert _flag(summit_flags.json()["items"], "F3") is False
    red_flags = other.get("/v1/workflows/modules")
    assert _flag(red_flags.json()["items"], "F2") is False

    blocked = other.post("/v1/workflows/modules/F2/trigger")
    assert blocked.status_code == 400
    accepted = owner.post("/v1/workflows/modules/F2/trigger")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["port"] == "EmailPort"
    with tenant_connection(APP, summit) as conn:
        with pytest.raises(WorkflowRejected):
            require_enabled(conn, "F3")

    turned = admin.put(f"/v1/platform/workflow-modules/{red}/F6", json={"enabled": True})
    assert turned.status_code == 200, turned.text
    assert turned.json()["enabled"] is True
    assert _flag(other.get("/v1/workflows/modules").json()["items"], "F6") is True
    assert _flag(owner.get("/v1/workflows/modules").json()["items"], "F6") is False
    assert other.post("/v1/workflows/modules/F6/trigger").status_code == 200
    assert owner.post("/v1/workflows/modules/F6/trigger").status_code == 400


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _flag(items: list[dict], key: str) -> bool:
    for item in items:
        if item["id"] == key:
            return bool(item["enabled"])
    raise AssertionError(key)
