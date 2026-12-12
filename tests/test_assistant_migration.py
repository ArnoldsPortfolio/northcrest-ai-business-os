"""Revision 0003 keeps row-level security on the Personal Assistant Agent tables."""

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
    "assistant_threads",
    "assistant_messages",
    "assistant_memories",
    "assistant_suggestions",
)


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _config() -> Config:
    root = Path(__file__).resolve().parents[1]
    return Config(str(root / "alembic.ini"))


def test_assistant_tables_force_row_level_security() -> None:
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
            INSERT INTO assistant_memories (tenant_id, kind, subject, content, source, status)
            VALUES (app_tenant(), 'fact', 'service_area', 'Summit Peak serves the seeded zips.', 'owner_stated', 'active')
            """
        )
    with tenant_connection(APP, red) as conn:
        visible = conn.execute("SELECT subject FROM assistant_memories").fetchall()
        partition = conn.execute("SELECT id FROM assistant_messages_2026_12").fetchall()
    assert visible == []
    assert partition == []


def test_revision_0003_downgrades_and_upgrades() -> None:
    os.environ["DATABASE_URL_MIGRATE"] = MIGRATE
    config = _config()
    try:
        command.downgrade(config, "0002_rls_allows_soft_delete")
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            row = conn.execute("SELECT to_regclass('public.assistant_threads') AS name").fetchone()
        assert row["name"] is None
    finally:
        command.upgrade(config, "head")
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT to_regclass('public.assistant_threads') AS name").fetchone()
    assert row["name"] == "assistant_threads"
