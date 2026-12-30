"""Job execution on Postgres: what the technician app records on a job, an idempotent record book for everything else the workflow writes, and truck stock.

Revision ID: 0081_job_execution_live
Revises: 0080_dispatch_live
"""

from alembic import op

revision = "0081_job_execution_live"
down_revision = "0080_dispatch_live"
branch_labels = None
depends_on = None

_TABLES = ("job_work", "job_records", "truck_stock")
_SQL = """
CREATE TABLE job_work (
  tenant_id uuid NOT NULL REFERENCES tenants (id),
  job_id uuid NOT NULL REFERENCES jobs (id),
  data jsonb NOT NULL DEFAULT '{}',
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, job_id)
);
CREATE TABLE job_records (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants (id),
  job_id uuid REFERENCES jobs (id),
  kind text NOT NULL CHECK (char_length(kind) BETWEEN 1 AND 40),
  idem_key text NOT NULL CHECK (char_length(idem_key) BETWEEN 1 AND 300),
  data jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, kind, idem_key)
);
CREATE INDEX job_records_job ON job_records (tenant_id, job_id, kind);
CREATE TABLE truck_stock (
  tenant_id uuid NOT NULL REFERENCES tenants (id),
  technician_id uuid NOT NULL REFERENCES technicians (id),
  sku text NOT NULL,
  qty integer NOT NULL DEFAULT 0 CHECK (qty >= 0),
  PRIMARY KEY (tenant_id, technician_id, sku)
);
"""


def upgrade() -> None:
    op.execute(_SQL)
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
