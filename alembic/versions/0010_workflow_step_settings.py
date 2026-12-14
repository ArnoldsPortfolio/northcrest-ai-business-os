"""Per-step settings on a tenant workflow. Follows 0009."""

from alembic import op

revision = "0010_workflow_step_settings"
down_revision = "0009_workflow_engine"
branch_labels = None
depends_on = None

_TABLE = "workflow_step_settings"


def upgrade() -> None:
    op.execute(_CREATE)
    op.execute(f"ALTER TABLE {_TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {_TABLE}")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {_TABLE} "
        "USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_TABLE} TO northcrest_app")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_TABLE} TO northcrest_worker")


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {_TABLE}")


_CREATE = """
CREATE TABLE workflow_step_settings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  workflow_id uuid NOT NULL REFERENCES tenant_workflows(id),
  node_key text NOT NULL CHECK (node_key ~ '^F([1-9]|1[0-9]|2[0-3])$'),
  step_id text NOT NULL CHECK (char_length(step_id) BETWEEN 1 AND 32),
  email text NOT NULL DEFAULT '',
  timeframe text NOT NULL DEFAULT '',
  delay_seconds integer,
  notes text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  CHECK (char_length(email) <= 200),
  CHECK (email = '' OR email ~ '^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$'),
  CHECK (char_length(timeframe) <= 40),
  CHECK (delay_seconds IS NULL OR delay_seconds BETWEEN 0 AND 2592000),
  CHECK (char_length(notes) <= 500)
);
CREATE UNIQUE INDEX workflow_step_settings_key
  ON workflow_step_settings (tenant_id, workflow_id, node_key, step_id)
  WHERE deleted_at IS NULL;
CREATE INDEX workflow_step_settings_workflow
  ON workflow_step_settings (tenant_id, workflow_id, node_key)
  WHERE deleted_at IS NULL;
CREATE TRIGGER workflow_step_settings_updated BEFORE UPDATE ON workflow_step_settings
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
