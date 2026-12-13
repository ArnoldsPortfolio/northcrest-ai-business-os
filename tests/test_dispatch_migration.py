"""Revision 0005 forces row-level security on the dispatch calendar tables."""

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
_TABLES = ("team_meetings", "quarterly_goals")


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _config() -> Config:
    root = Path(__file__).resolve().parents[1]
    return Config(str(root / "alembic.ini"))


def test_dispatch_tables_force_row_level_security() -> None:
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
            INSERT INTO quarterly_goals (tenant_id, title, goal_year, quarter, status, progress)
            VALUES (app_tenant(), 'Isolation goal', 2026, 4, 'planned', 0)
            """
        )
    with tenant_connection(APP, red) as conn:
        visible = conn.execute("SELECT title FROM quarterly_goals WHERE title = 'Isolation goal'").fetchall()
    assert visible == []


def test_revision_0005_downgrades_to_listen_preference() -> None:
    os.environ["DATABASE_URL_MIGRATE"] = MIGRATE
    config = _config()
    try:
        command.downgrade(config, "0004_listen_preference")
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            meetings = conn.execute("SELECT to_regclass('public.team_meetings') AS name").fetchone()
            column = conn.execute(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_name = 'technicians' AND column_name = 'user_id'
                """
            ).fetchone()
            listen = conn.execute("SELECT to_regclass('public.assistant_listen_preferences') AS name").fetchone()
        assert meetings["name"] is None
        assert column is None
        assert listen["name"] == "assistant_listen_preferences"
    finally:
        command.upgrade(config, "head")
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT to_regclass('public.quarterly_goals') AS name").fetchone()
    assert row["name"] == "quarterly_goals"
