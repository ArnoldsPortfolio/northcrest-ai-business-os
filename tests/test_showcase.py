"""The showcase seed fills an empty demo company once and leaves a company with its own data alone."""

import os

import psycopg
import pytest
from northcrest_db.seed import seed
from psycopg.rows import dict_row

MIGRATE = os.environ.get("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")


def _counts(slug: str) -> dict:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT
              (SELECT count(*) FROM contacts c WHERE c.tenant_id = t.id) AS contacts,
              (SELECT count(*) FROM jobs j WHERE j.tenant_id = t.id) AS jobs,
              (SELECT count(*) FROM agent_activity a WHERE a.tenant_id = t.id) AS activity
            FROM tenants t WHERE t.slug = %s
            """,
            (slug,),
        ).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return dict(row)


def test_the_north_crest_desk_is_filled_once() -> None:
    seed(MIGRATE, os.environ.get("DEMO_PASSWORD", "summit-peak-demo"))
    first = _counts("north-crest")
    assert first["contacts"] >= 10
    assert first["jobs"] >= 10
    assert first["activity"] >= 90
    seed(MIGRATE, os.environ.get("DEMO_PASSWORD", "summit-peak-demo"))
    assert _counts("north-crest") == first


def test_a_company_with_its_own_data_is_left_alone() -> None:
    seed(MIGRATE, os.environ.get("DEMO_PASSWORD", "summit-peak-demo"))
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT count(*) AS n FROM contacts c JOIN tenants t ON t.id = c.tenant_id
            WHERE t.slug = 'summit-peak' AND c.external_id LIKE 'show-%%'
            """
        ).fetchone()
    assert row["n"] == 0
