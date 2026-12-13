"""Revision 0004 keeps row-level security on the governance tables."""

import os
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from northcrest_db.session import tenant_connection
from psycopg.rows import dict_row

MIGRATE = os.environ.get("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
APP = os.environ.get("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")

_TABLES = (
    "policy_versions",
    "policy_documents",
    "agent_runs",
    "policy_decisions",
    "governed_actions",
    "verifier_verdicts",
    "violations",
    "banned_terms",
    "lessons",
    "eval_cases",
    "tenant_controls",
    "agent_controls",
    "usage_charges",
    "owner_alerts",
    "quarantine_items",
)


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def test_governance_tables_force_row_level_security() -> None:
    summit = _tenant("summit-peak")
    red = _tenant("red-mesa")
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        rows = conn.execute(
            """
            SELECT relname, relrowsecurity, relforcerowsecurity
            FROM pg_class
            WHERE relname = ANY(%s)
            """,
            (list(_TABLES),),
        ).fetchall()
    found = {row["relname"]: row for row in rows}
    for name in _TABLES:
        assert found[name]["relrowsecurity"] is True
        assert found[name]["relforcerowsecurity"] is True
    with tenant_connection(APP, summit) as conn:
        conn.execute(
            """
            INSERT INTO banned_terms (tenant_id, term, status, proposed_by)
            VALUES (app_tenant(), 'summit-only-term', 'active', 'owner')
            """
        )
    with tenant_connection(APP, red) as conn:
        visible = conn.execute("SELECT term FROM banned_terms").fetchall()
    assert visible == []


def test_worker_role_cannot_bypass_rls_and_claims_through_the_function() -> None:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'northcrest_worker'").fetchone()
        defined = conn.execute("SELECT to_regprocedure('claim_pending_outbox(integer)') AS name").fetchone()
    if row is None:
        pytest.skip("northcrest_worker is not installed")
    assert row["rolbypassrls"] is False
    assert defined["name"] is not None


def test_worker_source_does_not_scan_the_outbox_directly() -> None:
    root = Path(__file__).resolve().parents[1]
    worker = (root / "apps/worker/northcrest_worker/main.py").read_text(encoding="utf-8")
    roles = (root / "infra/docker/init-roles.sql").read_text(encoding="utf-8")
    assert "claim_pending_outbox" in worker
    assert "FOR UPDATE SKIP LOCKED" not in worker
    assert "NOSUPERUSER NOBYPASSRLS" in roles


def test_revision_0006_downgrades_to_dispatch_calendar() -> None:
    os.environ["DATABASE_URL_MIGRATE"] = MIGRATE
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    try:
        command.downgrade(config, "0005_dispatch_calendar")
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            policy = conn.execute("SELECT to_regclass('public.policy_versions') AS name").fetchone()
            meetings = conn.execute("SELECT to_regclass('public.team_meetings') AS name").fetchone()
            listen = conn.execute("SELECT to_regclass('public.assistant_listen_preferences') AS name").fetchone()
        assert policy["name"] is None
        assert meetings["name"] == "team_meetings"
        assert listen["name"] == "assistant_listen_preferences"
    finally:
        command.upgrade(config, "head")
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT to_regclass('public.policy_versions') AS name").fetchone()
    assert row["name"] == "policy_versions"
