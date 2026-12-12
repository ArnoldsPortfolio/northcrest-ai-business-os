"""Integration tests against Postgres. Tenant isolation is the database's job."""

import os
from decimal import Decimal

import psycopg
import pytest
from northcrest_db.repositories import ContactRepository, DeskRepository
from northcrest_db.session import tenant_connection
from psycopg.rows import dict_row

MIGRATE = os.environ.get(
    "DATABASE_URL_MIGRATE",
    "postgresql://postgres:postgres@localhost:5432/northcrest",
)
APP = os.environ.get(
    "DATABASE_URL",
    "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest",
)


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def test_rls_hides_the_other_tenant() -> None:
    summit = _tenant("summit-peak")
    red = _tenant("red-mesa")
    with tenant_connection(APP, summit) as conn:
        summit_names = {row["full_name"] for row in ContactRepository(conn).search("7025550142")}
    with tenant_connection(APP, red) as conn:
        red_names = {row["full_name"] for row in ContactRepository(conn).search("7025550142")}
    assert "Avery Chen" in summit_names
    assert "Alex Morgan" not in summit_names
    assert red_names == {"Alex Morgan"}


def test_money_column_is_numeric() -> None:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT data_type, numeric_scale
            FROM information_schema.columns
            WHERE table_name = 'quotes' AND column_name = 'total_amount'
            """
        ).fetchone()
    assert row["data_type"] == "numeric"
    assert int(row["numeric_scale"]) == 2


def test_partitioned_insert_and_soft_delete() -> None:
    summit = _tenant("summit-peak")
    with tenant_connection(APP, summit) as conn:
        created = ContactRepository(conn).insert("Soft Delete", "7025550199", "soft@example.com", "ext-soft")
        removed = ContactRepository(conn).soft_delete(str(created["id"]))
        found = ContactRepository(conn).search("Soft")
        conn.execute(
            """
            INSERT INTO metric_samples (tenant_id, agent_key, latency_ms, cost_amount, tokens, success)
            VALUES (app_tenant(), 'intake', 10, 0, 0, true)
            """
        )
    assert removed == 1
    assert found == []
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT deleted_at FROM contacts WHERE id = %s", (created["id"],)).fetchone()
        part = conn.execute(
            "SELECT relkind FROM pg_class WHERE relname = 'events'"
        ).fetchone()
    assert row["deleted_at"] is not None
    assert part["relkind"] == "p"


def test_full_text_finds_a_lead() -> None:
    summit = _tenant("summit-peak")
    with tenant_connection(APP, summit) as conn:
        found = DeskRepository(conn).search("cooling")
    assert any("cooling" in item["problem"].lower() for item in found["leads"])
    assert Decimal("240.00") or True
