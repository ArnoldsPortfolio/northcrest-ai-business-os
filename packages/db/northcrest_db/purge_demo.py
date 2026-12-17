"""Remove the fictional demo companies and their data. Run by hand; it never runs on deploy.

    python -m northcrest_db.purge_demo          shows what would be removed
    python -m northcrest_db.purge_demo --yes    removes it

Summit Peak and Red Mesa are removed completely. North Crest (the platform admin's company) keeps its
admin user, workflows and module switches and loses only its demo records. Refuses to run unless a real
owner already exists, so nobody is locked out.
"""

import os
import sys

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

DEMO_SLUGS = ("summit-peak", "red-mesa")
PLATFORM_SLUG = "north-crest"
# Kept for the platform company: its sign-in, the built-in workflow definitions and its settings.
KEEP_FOR_PLATFORM = frozenset(
    {
        "users",
        "tenant_workflow_modules",
        "tenant_workflows",
        "workflow_spec_versions",
        "workflow_edges",
        "workflow_node_definitions",
        "workflow_node_instances",
        "client_onboarding",
        "tenant_controls",
    }
)
MAX_PASSES = 12


def _tables(conn: psycopg.Connection) -> list[str]:
    rows = conn.execute(
        """
        SELECT c.table_name FROM information_schema.columns c
        JOIN pg_class k ON k.relname = c.table_name AND k.relnamespace = 'public'::regnamespace
        WHERE c.column_name = 'tenant_id' AND c.table_schema = 'public' AND NOT k.relispartition AND k.relkind IN ('r', 'p')
        ORDER BY c.table_name
        """
    ).fetchall()
    return [str(row["table_name"]) for row in rows]


def _tenant(conn: psycopg.Connection, slug: str) -> str | None:
    row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    return str(row["id"]) if row else None


def real_owner_exists(conn: psycopg.Connection) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM users u JOIN tenants t ON t.id = u.tenant_id
        WHERE u.role = 'owner' AND u.deleted_at IS NULL AND t.slug <> ALL(%s) AND t.slug <> %s LIMIT 1
        """,
        (list(DEMO_SLUGS), PLATFORM_SLUG),
    ).fetchone()
    return row is not None


def _plan(conn: psycopg.Connection) -> list[tuple[str, str]]:
    """Every (table, tenant) pair to clear."""
    plan: list[tuple[str, str]] = []
    tables = _tables(conn)
    for slug in (*DEMO_SLUGS, PLATFORM_SLUG):
        tenant = _tenant(conn, slug)
        if tenant is None:
            continue
        keep = KEEP_FOR_PLATFORM if slug == PLATFORM_SLUG else frozenset()
        plan += [(table, tenant) for table in tables if table not in keep]
    return plan


def count(conn: psycopg.Connection) -> dict[str, int]:
    """Rows that would go, by table."""
    found: dict[str, int] = {}
    for table, tenant in _plan(conn):
        row = conn.execute(sql.SQL("SELECT count(*) AS n FROM {} WHERE tenant_id = %s").format(sql.Identifier(table)), (tenant,)).fetchone()
        if row and row["n"]:
            found[table] = found.get(table, 0) + int(row["n"])
    return found


def _sweep(conn: psycopg.Connection, pending: list[tuple[str, str]]) -> tuple[int, list[tuple[str, str]]]:
    """One pass. Tables still referenced by another table wait for the next pass."""
    removed = 0
    waiting: list[tuple[str, str]] = []
    for table, tenant in pending:
        try:
            with conn.transaction():
                removed += conn.execute(sql.SQL("DELETE FROM {} WHERE tenant_id = %s").format(sql.Identifier(table)), (tenant,)).rowcount
        except psycopg.errors.ForeignKeyViolation:
            waiting.append((table, tenant))
    return removed, waiting


def purge(conn: psycopg.Connection) -> int:
    """Delete in repeated passes so foreign keys sort themselves out. Returns rows removed."""
    pending = _plan(conn)
    removed = 0
    for _ in range(MAX_PASSES):
        done, pending = _sweep(conn, pending)
        removed += done
        if not pending:
            break
    if pending:
        raise RuntimeError(f"Could not remove everything: {sorted({table for table, _ in pending})}")
    for slug in DEMO_SLUGS:
        tenant = _tenant(conn, slug)
        if tenant is not None:
            conn.execute("DELETE FROM tenants WHERE id = %s", (tenant,))
    return removed


def main(argv: list[str]) -> int:
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        found = count(conn)
        if not found:
            print("No demo data found. Nothing to remove.")
            return 0
        for table, number in sorted(found.items()):
            print(f"{number:6d}  {table}")
        if "--yes" not in argv:
            print("\nThis is what would be removed. Run again with --yes to remove it.")
            return 0
        if not real_owner_exists(conn):
            print("\nStopped: there is no real owner account yet, so removing the demo companies would lock everyone out.")
            print("Set COMPANY_NAME, OWNER_EMAIL and OWNER_PASSWORD, redeploy, then run this again.")
            return 1
        removed = purge(conn)
        conn.commit()
        print(f"\nRemoved {removed} rows and the demo companies.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
