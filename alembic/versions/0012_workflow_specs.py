"""Versioned workflow specs. The canvas and the engine read this table.

tenant_workflows stays the named graph. Each save appends a spec version.
The instance rows are rewritten from that spec in the same transaction.
"""

from alembic import op

revision = "0012_workflow_specs"
down_revision = "0011_workflow_modules"
branch_labels = None
depends_on = None

_TABLE = "workflow_spec_versions"


def upgrade() -> None:
    op.execute(_CREATE)
    op.execute(f"ALTER TABLE {_TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(_POLICY)
    op.execute(_GRANTS)


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {_TABLE}")


_CREATE = """
CREATE TABLE workflow_spec_versions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  workflow_id uuid NOT NULL REFERENCES tenant_workflows(id),
  version integer NOT NULL CHECK (version > 0),
  content_hash text NOT NULL CHECK (char_length(content_hash) = 64),
  spec jsonb NOT NULL,
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX workflow_spec_versions_one
  ON workflow_spec_versions (tenant_id, workflow_id, version) WHERE deleted_at IS NULL;
CREATE INDEX workflow_spec_versions_latest
  ON workflow_spec_versions (tenant_id, workflow_id, version DESC) WHERE deleted_at IS NULL;
"""

_POLICY = """
DROP POLICY IF EXISTS tenant_isolation ON workflow_spec_versions;
CREATE POLICY tenant_isolation ON workflow_spec_versions
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
"""

_GRANTS = """
GRANT SELECT, INSERT, UPDATE, DELETE ON workflow_spec_versions TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON workflow_spec_versions TO northcrest_worker;
"""
