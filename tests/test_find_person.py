"""Assistant lookup finds a person by name, including leads."""

import os
from datetime import datetime, timezone

import psycopg
from northcrest_adapters.fleet_read import PostgresFleetRead
from northcrest_assistant.tools import ToolRunner
from northcrest_db.session import tenant_connection

os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
DSN = os.environ["DATABASE_URL"]


class _Clock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


def _tenant() -> str:
    with psycopg.connect(MIGRATE) as conn:
        return str(conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0])


def test_find_person_returns_a_lead_named_alex() -> None:
    tenant = _tenant()
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = 'Alex Chen Lookup')")
        conn.execute("DELETE FROM contacts WHERE full_name = 'Alex Chen Lookup'")
        contact = conn.execute(
            "INSERT INTO contacts (tenant_id, full_name) VALUES (%s, 'Alex Chen Lookup') RETURNING id",
            (tenant,),
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO leads (tenant_id, contact_id, source, status, stage, problem, urgency)
            VALUES (%s, %s, 'test', 'open', 'new', 'Call', 'routine')
            """,
            (tenant, contact),
        )
    try:
        with tenant_connection(DSN, tenant) as conn:
            fleet = PostgresFleetRead(conn)
            found = fleet.find_person("Alex Chen")
            leads = fleet.list_records("leads", 50)
            counts = fleet.counts()
            looked = ToolRunner(fleet, _Clock()).run("find_person", {"name": "Alex Chen"})
        names = [row["full_name"] for row in found]
        assert "Alex Chen Lookup" in names
        assert any(row.get("full_name") == "Alex Chen Lookup" for row in leads)
        assert "customers" in counts
        assert any(row["full_name"] == "Alex Chen Lookup" for row in looked["matches"])
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = 'Alex Chen Lookup')")
            conn.execute("DELETE FROM contacts WHERE full_name = 'Alex Chen Lookup'")
