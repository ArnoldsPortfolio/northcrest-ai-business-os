"""First-run setup with no demo data: the platform admin and, when asked, one real company with its owner.

Every value comes from the environment. Safe to run on every start: it only creates what is missing.
"""

import os
import re
from collections.abc import Mapping

import psycopg
from psycopg.rows import dict_row

from northcrest_db.platform_admin import PlatformAdminAccount
from northcrest_db.seed import _CONFIG, _ensure_code_workflows, _insert_tenant, _modules, _user

PLATFORM_SLUG = "north-crest"
_REAL_CONFIG = {**_CONFIG, "service_zips": []}


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48]


def bootstrap(migrate_dsn: str, environ: Mapping[str, str] | None = None) -> list[str]:
    """Returns plain lines saying what was created or skipped."""
    env = os.environ if environ is None else environ
    said: list[str] = []
    with psycopg.connect(migrate_dsn, row_factory=dict_row) as conn:
        said += _platform(conn, env)
        said += _company(conn, env)
        _ensure_code_workflows(conn)
    return said


def _exists(conn: psycopg.Connection, slug: str) -> bool:
    return conn.execute("SELECT 1 FROM tenants WHERE slug = %s", (slug,)).fetchone() is not None


def _platform(conn: psycopg.Connection, env: Mapping[str, str]) -> list[str]:
    if _exists(conn, PLATFORM_SLUG):
        return []
    if not env.get("PLATFORM_ADMIN_PASSWORD", "").strip():
        return ["Platform admin not created: PLATFORM_ADMIN_PASSWORD is not set."]
    account = PlatformAdminAccount.from_environ(env)
    tenant = _insert_tenant(conn, PLATFORM_SLUG, "North Crest Ventures", _REAL_CONFIG)
    _user(conn, tenant, account.email, account.full_name, "platform_admin", account.password)
    _modules(conn, tenant, PLATFORM_SLUG)
    return [f"Created the platform admin {account.email}."]


def _company(conn: psycopg.Connection, env: Mapping[str, str]) -> list[str]:
    name = env.get("COMPANY_NAME", "").strip()
    email = env.get("OWNER_EMAIL", "").strip().lower()
    password = env.get("OWNER_PASSWORD", "").strip()
    if not (name and email and password):
        return []
    slug = slugify(name)
    if not slug:
        return ["Company not created: COMPANY_NAME has no letters or numbers."]
    if _exists(conn, slug):
        return []
    tenant = _insert_tenant(conn, slug, name, _REAL_CONFIG)
    if env.get("COMPANY_TIMEZONE", "").strip():
        conn.execute("UPDATE tenants SET timezone = %s WHERE id = %s", (env["COMPANY_TIMEZONE"].strip(), tenant))
    _user(conn, tenant, email, env.get("OWNER_FULL_NAME", "").strip() or "Owner", "owner", password)
    _modules(conn, tenant, "summit-peak")
    return [f"Created {name} with owner {email}. First sign-in starts setup."]


def main() -> None:
    for line in bootstrap(os.environ["DATABASE_URL_MIGRATE"]):
        print(line)


if __name__ == "__main__":
    main()
