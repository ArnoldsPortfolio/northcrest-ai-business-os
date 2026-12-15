"""Create a workflow, activate it, and run F1. Tenant id stays on the session."""

import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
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
RED_TENANT = "00000000-0000-0000-0000-000000000099"
_LEAD = {
    "source": "web_form",
    "name": "Casey Nguyen",
    "contact": {"phone": "7025550188", "email": "casey.nguyen@example.com"},
    "message": "The AC is warm",
    "service_requested": "cooling",
}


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


def test_openapi_lists_the_workflow_catalog() -> None:
    paths = app.openapi()["paths"]
    assert "/v1/workflows/nodes" in paths
    assert "/v1/workflows/{workflow_id}/runs" in paths


def test_owner_creates_activates_and_runs_f1(client: TestClient) -> None:
    summit = _summit()
    _login(client, "jordan.hale@summitpeak.example")
    token = f"{uuid4().int % 100000000:08d}"
    lead = {
        **_LEAD,
        "external_id": f"casey-{token}",
        "contact": {"phone": f"702{token}", "email": f"casey.{token}@example.com"},
    }
    key = f"casey-{token}"
    catalog = client.get("/v1/workflows/nodes")
    assert catalog.status_code == 200, catalog.text
    items = catalog.json()["items"]
    assert [item["id"] for item in items] == [f"F{index}" for index in range(1, 24)]
    assert items[0]["runnable"] is True
    assert items[1]["runnable"] is False

    created = client.post(
        "/v1/workflows",
        json={
            "name": "New lead",
            "tenant_id": RED_TENANT,
            "nodes": [{"instance_key": "capture", "node_key": "F1", "config": {}, "position_x": 40, "position_y": 80}],
            "edges": [],
        },
    )
    assert created.status_code == 201, created.text
    workflow_id = created.json()["id"]
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT tenant_id FROM tenant_workflows WHERE id = %s", (workflow_id,)).fetchone()
    assert str(row["tenant_id"]) == summit

    draft = client.post("/v1/workflows", json={"name": "Soon", "nodes": [{"instance_key": "a", "node_key": "F2"}], "edges": []})
    assert draft.status_code == 201, draft.text
    assert client.post(f"/v1/workflows/{draft.json()['id']}/activate").status_code == 400

    active = client.post(f"/v1/workflows/{workflow_id}/activate")
    assert active.status_code == 200, active.text
    assert active.json()["status"] == "active"

    first = client.post(f"/v1/workflows/{workflow_id}/runs", json={"idempotency_key": key, "input": lead, "tenant_id": RED_TENANT})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "succeeded"
    assert body["output"]["routing_decision"]["target"] == "F2"
    assert body["output"]["routing_decision"]["channel"] == "email"
    assert body["output"]["lead_id"]
    assert body["steps"][0]["status"] == "succeeded"
    assert body["steps"][0]["node_key"] == "F1"

    second = client.post(f"/v1/workflows/{workflow_id}/runs", json={"idempotency_key": key, "input": lead})
    assert second.status_code == 200
    assert second.json()["id"] == body["id"]

    listed = client.get(f"/v1/workflows/{workflow_id}/runs?limit=1")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["id"] == body["id"]
    steps = client.get(f"/v1/workflows/runs/{body['id']}/steps")
    assert steps.status_code == 200
    assert steps.json()["items"][0]["node_key"] == "F1"

    dead = client.post(
        "/v1/workflows",
        json={
            "name": "Bad lead",
            "nodes": [{"instance_key": "capture", "node_key": "F1", "config": {"max_retries": 0, "backoff_seconds": 0}}],
            "edges": [],
        },
    )
    assert dead.status_code == 201, dead.text
    dead_id = dead.json()["id"]
    assert client.post(f"/v1/workflows/{dead_id}/activate").status_code == 200
    failed = client.post(
        f"/v1/workflows/{dead_id}/runs",
        json={"idempotency_key": "casey-bad", "input": {**_LEAD, "contact": {"phone": "", "email": ""}}},
    )
    assert failed.status_code == 200, failed.text
    assert failed.json()["status"] == "dead_letter"
    assert failed.json()["handoff_target"] == "F23"


def test_a_stale_save_is_rejected_and_rollback_appends_a_version(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    created = client.post("/v1/workflows", json={"name": "Desk", "nodes": [], "edges": []})
    assert created.status_code == 201, created.text
    workflow_id = created.json()["id"]
    assert created.json()["version"] == 1
    node = {
        "id": "soon",
        "node_key": "F2",
        "kind": "flow",
        "title": "Speed-to-lead",
        "config": {},
        "policy": {"autonomy": "manual", "sends": "none", "after_node": "", "after_result": ""},
        "x": 10,
        "y": 20,
    }
    saved = client.put(
        f"/v1/workflows/{workflow_id}",
        json={"name": "Desk", "base_version": 1, "spec": {"key": "", "name": "Desk", "nodes": [node], "edges": []}},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["version"] == 2
    stale = client.put(
        f"/v1/workflows/{workflow_id}",
        json={"name": "Desk", "base_version": 1, "spec": {"key": "", "name": "Desk", "nodes": [], "edges": []}},
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["version"] == 2
    assert "changed elsewhere" in stale.json()["detail"]["message"]
    diff = client.get(f"/v1/workflows/{workflow_id}/diff?left=1&right=2")
    assert diff.status_code == 200, diff.text
    assert diff.json()["added_nodes"] == ["Speed-to-lead"]
    rolled = client.post(f"/v1/workflows/{workflow_id}/rollback", json={"version": 1, "base_version": 2})
    assert rolled.status_code == 200, rolled.text
    assert rolled.json()["version"] == 3
    assert rolled.json()["spec"]["nodes"] == []


def test_owner_cannot_start_a_demo_and_another_tenant_cannot_see_it(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    created = client.post(
        "/v1/workflows",
        json={"name": "Monitor draft", "nodes": [{"instance_key": "n1", "node_key": "F1"}], "edges": []},
    )
    assert created.status_code == 201, created.text
    workflow_id = created.json()["id"]
    assert client.get(f"/v1/workflows/{workflow_id}/live").json()["status"] == "idle"
    assert client.post(f"/v1/workflows/{workflow_id}/demo").status_code == 403
    admin = TestClient(app)
    _login(admin, PlatformAdminAccount.EMAIL)
    assert admin.get(f"/v1/workflows/{workflow_id}/live").status_code == 404
    own = admin.post("/v1/workflows", json={"name": "Admin monitor", "nodes": [{"instance_key": "n1", "node_key": "F1"}], "edges": []})
    assert own.status_code == 201, own.text
    started = admin.post(f"/v1/workflows/{own.json()['id']}/demo")
    assert started.status_code == 200, started.text
    assert started.json()["demo"] is True
    assert started.json()["steps"][0]["status"] == "running"
    assert client.get(f"/v1/workflows/{own.json()['id']}/live").status_code == 404


def test_technician_cannot_run_a_workflow(client: TestClient) -> None:
    _login(client, "riley.brooks@summitpeak.example")
    refused = client.get("/v1/workflows/nodes")
    assert refused.status_code == 403


def test_platform_admin_saves_a_draft_on_the_session_tenant(client: TestClient) -> None:
    _login(client, PlatformAdminAccount.EMAIL)
    created = client.post(
        "/v1/workflows",
        json={"name": "Admin draft", "tenant_id": RED_TENANT, "nodes": [{"instance_key": "soon", "node_key": "F2"}], "edges": []},
    )
    assert created.status_code == 201, created.text
    workflow_id = created.json()["id"]
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT tenant_id FROM tenant_workflows WHERE id = %s", (workflow_id,)).fetchone()
        crest = conn.execute("SELECT id FROM tenants WHERE slug = 'north-crest'").fetchone()
    assert str(row["tenant_id"]) == str(crest["id"])
    assert str(row["tenant_id"]) != RED_TENANT
    assert client.post(f"/v1/workflows/{workflow_id}/activate").status_code == 400
