"""Import batches and per-row results. Consent on a row is always unknown."""

from alembic import op

revision = "0018_import_batches"
down_revision = "0017_client_onboarding"
branch_labels = None
depends_on = None

_TABLES = ("import_batches", "import_rows")


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        _isolate(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS import_rows")
    op.execute("DROP TABLE IF EXISTS import_batches")


def _isolate(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        "USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


_CREATE = """
CREATE TABLE import_batches (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  actor_user_id uuid,
  target text NOT NULL CHECK (target IN ('leads', 'appointments')),
  status text NOT NULL CHECK (status IN ('dry_run', 'committed', 'rejected')),
  content_sha256 text NOT NULL,
  mapping_sha256 text NOT NULL,
  byte_size integer NOT NULL,
  row_count integer NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX import_batches_replay
  ON import_batches (tenant_id, content_sha256, target, mapping_sha256)
  WHERE deleted_at IS NULL AND status = 'committed';

CREATE TABLE import_rows (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  batch_id uuid NOT NULL REFERENCES import_batches(id),
  row_number integer NOT NULL,
  consent text NOT NULL DEFAULT 'unknown' CHECK (consent = 'unknown'),
  outcome text NOT NULL CHECK (outcome IN ('valid', 'error', 'duplicate', 'conflict', 'imported', 'skipped')),
  message text NOT NULL DEFAULT '',
  file_claim text NOT NULL DEFAULT '',
  external_id text NOT NULL DEFAULT '',
  payload jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX import_rows_batch ON import_rows (tenant_id, batch_id, row_number);
"""
