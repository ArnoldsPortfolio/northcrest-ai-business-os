"""Real deployments start with no demo data, and the demo companies can be removed on request.

Uses its own scratch database so the shared test data is untouched.
"""

import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from northcrest_db.bootstrap import bootstrap, slugify
from northcrest_db.migrate import upgrade
from northcrest_db.seed import seed
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ["DATABASE_URL_MIGRATE"]
NAME = "nc_demo_removal_test"


def _dsn() -> str:
    head, _, _ = BASE.rpartition("/")
    return f"{head}/{NAME}"


@pytest.fixture()
def scratch():
    with psycopg.connect(BASE, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {NAME}")
        admin.execute(f"CREATE DATABASE {NAME}")
    with psycopg.connect(_dsn(), autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    saved = os.environ["DATABASE_URL_MIGRATE"]
    upgrade(_dsn())
    os.environ["DATABASE_URL_MIGRATE"] = saved
    yield _dsn()
    with psycopg.connect(BASE, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")


def _count(dsn: str, sql: str, *args) -> int:
    with psycopg.connect(dsn) as conn:
        return int(conn.execute(sql, args).fetchone()[0])


def test_slugs_are_tidy() -> None:
    assert slugify("Ridge Line Heating & Air!") == "ridge-line-heating-air"


def test_bootstrap_creates_no_demo_data_and_one_real_company(scratch: str) -> None:
    env = {
        "PLATFORM_ADMIN_PASSWORD": "pw-platform",
        "COMPANY_NAME": "Ridge Line Heating",
        "OWNER_EMAIL": "Owner@Ridgeline.example",
        "OWNER_PASSWORD": "pw-owner-real",
        "OWNER_FULL_NAME": "Real Owner",
    }
    first = bootstrap(scratch, env)
    assert len(first) == 2
    assert bootstrap(scratch, env) == []
    assert _count(scratch, "SELECT count(*) FROM tenants") == 2
    assert _count(scratch, "SELECT count(*) FROM tenants WHERE slug IN ('summit-peak','red-mesa')") == 0
    assert _count(scratch, "SELECT count(*) FROM contacts") == 0
    assert _count(scratch, "SELECT count(*) FROM users WHERE email = %s AND role = 'owner'", "owner@ridgeline.example") == 1
    assert _count(scratch, "SELECT count(*) FROM client_onboarding") == 0
    assert _count(scratch, "SELECT count(*) FROM users WHERE email LIKE '%%.example' AND email NOT LIKE 'owner@%%'") == 0


def test_without_company_settings_only_the_platform_admin_is_made(scratch: str) -> None:
    said = bootstrap(scratch, {"PLATFORM_ADMIN_PASSWORD": "pw-platform"})
    assert said == ["Created the platform admin admin@test.com."]
    assert bootstrap(scratch, {}) == []
    assert _count(scratch, "SELECT count(*) FROM tenants") == 1


def test_demo_data_is_removed_but_the_real_company_and_admin_stay(scratch: str) -> None:
    os.environ.setdefault("PLATFORM_ADMIN_PASSWORD", "ci-platform-admin")
    seed(scratch, "demo-pw")
    assert _count(scratch, "SELECT count(*) FROM contacts") > 0
    bootstrap(scratch, {"COMPANY_NAME": "Ridge Line Heating", "OWNER_EMAIL": "owner@ridgeline.example", "OWNER_PASSWORD": "pw-owner-real"})
    with psycopg.connect(scratch, row_factory=dict_row) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'ridge-line-heating'").fetchone()["id"]
        conn.execute("INSERT INTO contacts (tenant_id, full_name, phone, email) VALUES (%s, 'Real Customer', '3035550999', 'real@example.test')", (tenant,))
        conn.commit()
    env = {**os.environ, "DATABASE_URL_MIGRATE": scratch, "PYTHONPATH": os.pathsep.join(sys.path)}
    shown = subprocess.run([sys.executable, "-m", "northcrest_db.purge_demo"], env=env, capture_output=True, text=True, check=True)
    assert "contacts" in shown.stdout and "Run again with --yes" in shown.stdout
    assert _count(scratch, "SELECT count(*) FROM tenants WHERE slug = 'summit-peak'") == 1
    done = subprocess.run([sys.executable, "-m", "northcrest_db.purge_demo", "--yes"], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert _count(scratch, "SELECT count(*) FROM tenants WHERE slug IN ('summit-peak','red-mesa')") == 0
    assert _count(scratch, "SELECT count(*) FROM contacts") == 1
    assert _count(scratch, "SELECT count(*) FROM contacts WHERE full_name = 'Real Customer'") == 1
    assert _count(scratch, "SELECT count(*) FROM users WHERE role = 'platform_admin'") == 1
    assert _count(scratch, "SELECT count(*) FROM users WHERE role = 'owner' AND email = 'owner@ridgeline.example'") == 1
    assert _count(scratch, "SELECT count(*) FROM tenant_workflows") > 0
    again = subprocess.run([sys.executable, "-m", "northcrest_db.purge_demo", "--yes"], env=env, capture_output=True, text=True, check=True)
    assert "Nothing to remove" in again.stdout


def test_removal_refuses_when_nobody_real_could_sign_in(scratch: str) -> None:
    os.environ.setdefault("PLATFORM_ADMIN_PASSWORD", "ci-platform-admin")
    seed(scratch, "demo-pw")
    env = {**os.environ, "DATABASE_URL_MIGRATE": scratch, "PYTHONPATH": os.pathsep.join(sys.path)}
    refused = subprocess.run([sys.executable, "-m", "northcrest_db.purge_demo", "--yes"], env=env, capture_output=True, text=True)
    assert refused.returncode == 1 and "lock everyone out" in refused.stdout
    assert _count(scratch, "SELECT count(*) FROM tenants WHERE slug = 'summit-peak'") == 1
