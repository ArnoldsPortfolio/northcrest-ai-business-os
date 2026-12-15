"""Tenant A cannot see tenant B's workflows or runs."""

import os
from uuid import uuid4

import psycopg
import pytest
from northcrest_db.session import tenant_connection
from northcrest_workflows.errors import WorkflowNotFound
from northcrest_workflows.registry import production_registry
from northcrest_workflows.service import read_activity
from northcrest_workflows.store import WorkflowStore
from psycopg.rows import dict_row

MIGRATE = os.environ.get("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
APP = os.environ.get("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _owner(email: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM users WHERE email = %s", (email,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def test_workflows_and_runs_stay_inside_the_tenant() -> None:
    summit = _tenant("summit-peak")
    red = _tenant("red-mesa")
    owner = _owner("jordan.hale@summitpeak.example")
    registry = production_registry()
    node = {"instance_key": "a", "node_key": "F1", "config": {}, "position_x": 10, "position_y": 20}
    with tenant_connection(APP, summit) as conn:
        store = WorkflowStore(conn)
        store.sync(registry)
        created = store.insert_workflow("Summit capture", [node], [], owner)
        run, claimed = store.claim_run(created["id"], f"summit-{uuid4()}", {"source": "web_form"}, owner)
        assert claimed is True
        store.finish_run(str(run["id"]), "succeeded", {"ok": True}, "", "F2")
    with tenant_connection(APP, red) as conn:
        store = WorkflowStore(conn)
        ids = {item["id"] for item in store.list_workflows(100, None)["items"]}
        assert created["id"] not in ids
        with pytest.raises(WorkflowNotFound):
            store.get_workflow(created["id"])
        with pytest.raises(WorkflowNotFound):
            store.get_run(str(run["id"]))
        with pytest.raises(WorkflowNotFound):
            read_activity(conn, created["id"])
        visible = conn.execute("SELECT id FROM workflow_runs WHERE id = %(id)s", {"id": run["id"]}).fetchall()
        assert visible == []
        store.sync(registry)
        own = {row["id"] for row in store.list_definitions()}
    with tenant_connection(APP, summit) as conn:
        theirs = conn.execute(
            "SELECT tenant_id FROM workflow_node_definitions WHERE node_key = 'F1' AND deleted_at IS NULL"
        ).fetchone()
    assert "F1" in own
    assert str(theirs["tenant_id"]) == summit


def test_catalog_sync_does_not_touch_department_access() -> None:
    summit = _tenant("summit-peak")
    with tenant_connection(APP, summit) as conn:
        before = conn.execute("SELECT count(*) AS n FROM assistant_department_access").fetchone()
        WorkflowStore(conn).sync(production_registry())
        after = conn.execute("SELECT count(*) AS n FROM assistant_department_access").fetchone()
        nodes = conn.execute("SELECT count(*) AS n FROM workflow_node_definitions WHERE deleted_at IS NULL").fetchone()
    assert after["n"] == before["n"]
    assert nodes["n"] == 23
