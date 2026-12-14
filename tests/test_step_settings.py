"""Diagram steps and the settings saved on a tenant workflow."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.session import tenant_connection
from northcrest_workflows.diagrams import DIAGRAMS
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]


def test_every_diagram_has_steps_and_an_image() -> None:
    assert list(DIAGRAMS) == [f"F{index}" for index in range(1, 24)]
    first = DIAGRAMS["F1"]
    assert first.image == "/workflows/F1.png"
    assert any(step.id == "n1" for step in first.steps)
    from northcrest_workflows.flow_graph import edges_for

    f1_edges = edges_for("F1")
    assert ("s", "n1", "") in f1_edges
    f2_edges = edges_for("F2")
    assert f2_edges
    assert {step.id for step in DIAGRAMS["F2"].steps}.issuperset({source for source, _target, _label in f2_edges})
    for diagram in DIAGRAMS.values():
        assert diagram.steps
        for step in diagram.steps:
            assert 0 <= step.x <= 100
            assert 0 <= step.y <= 100


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"})
    assert response.status_code == 200, response.text


def _workflow(client: TestClient) -> str:
    created = client.post("/v1/workflows", json={"name": "Diagram settings", "nodes": [], "edges": []})
    assert created.status_code == 201, created.text
    return created.json()["id"]


def test_owner_saves_a_step_and_reads_it_back(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    workflow_id = _workflow(client)
    saved = client.put(
        f"/v1/workflows/{workflow_id}/diagrams/F2/steps/a1",
        json={"email": "desk@summitpeak.example", "timeframe": "60s", "delay_seconds": 30, "notes": "First reply"},
    )
    assert saved.status_code == 200, saved.text
    loaded = client.get(f"/v1/workflows/{workflow_id}/diagrams/F2")
    assert loaded.status_code == 200, loaded.text
    body = loaded.json()
    assert body["image"] == "/workflows/F2.png"
    step = next(item for item in body["steps"] if item["id"] == "a1")
    assert step["setting"]["email"] == "desk@summitpeak.example"
    assert step["setting"]["timeframe"] == "60s"
    assert step["setting"]["delay_seconds"] == 30
    again = client.get(f"/v1/workflows/{workflow_id}/diagrams/F2")
    kept = next(item for item in again.json()["steps"] if item["id"] == "a1")
    assert kept["setting"]["notes"] == "First reply"


def test_bad_step_and_bad_email_are_rejected(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    workflow_id = _workflow(client)
    missing = client.put(
        f"/v1/workflows/{workflow_id}/diagrams/F2/steps/not-a-step",
        json={"email": "desk@summitpeak.example"},
    )
    assert missing.status_code == 400
    rejected = client.put(
        f"/v1/workflows/{workflow_id}/diagrams/F2/steps/a1",
        json={"email": "not-an-email"},
    )
    assert rejected.status_code == 422


def test_another_tenant_cannot_read_the_settings(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    workflow_id = _workflow(client)
    saved = client.put(
        f"/v1/workflows/{workflow_id}/diagrams/F23/steps/a5",
        json={"notes": "Dead letter copy"},
    )
    assert saved.status_code == 200, saved.text
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        red = conn.execute("SELECT id FROM tenants WHERE slug = 'red-mesa'").fetchone()
    if red is None:
        pytest.skip("seed data is not loaded")
    with tenant_connection(APP, str(red["id"])) as conn:
        visible = conn.execute(
            "SELECT id FROM workflow_step_settings WHERE workflow_id = %(id)s",
            {"id": workflow_id},
        ).fetchall()
    assert visible == []


def test_technician_cannot_save_step_settings(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    workflow_id = _workflow(client)
    other = TestClient(app)
    _login(other, "riley.brooks@summitpeak.example")
    refused = other.put(f"/v1/workflows/{workflow_id}/diagrams/F1/steps/n1", json={"notes": "no"})
    assert refused.status_code == 403
