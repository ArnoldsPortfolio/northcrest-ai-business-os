"""Tenant workflow graphs, runs, and the F-node catalog. Follows 0008."""

from alembic import op

revision = "0009_workflow_engine"
down_revision = "0008_agent_chat_history"
branch_labels = None
depends_on = None

_TABLES = (
    "workflow_node_definitions",
    "tenant_workflows",
    "workflow_node_instances",
    "workflow_edges",
    "workflow_runs",
    "workflow_run_steps",
)


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        _isolate(table)


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute("DROP INDEX IF EXISTS leads_assigned_live")
    op.execute("ALTER TABLE leads DROP COLUMN IF EXISTS assigned_user_id")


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
ALTER TABLE leads ADD COLUMN IF NOT EXISTS assigned_user_id uuid REFERENCES users(id);
CREATE INDEX IF NOT EXISTS leads_assigned_live ON leads (tenant_id, assigned_user_id)
  WHERE deleted_at IS NULL AND assigned_user_id IS NOT NULL;

CREATE TABLE workflow_node_definitions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  node_key text NOT NULL CHECK (node_key ~ '^F([1-9]|1[0-9]|2[0-3])$'),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 160),
  version text NOT NULL,
  department text NOT NULL,
  summary text NOT NULL DEFAULT '',
  runnable boolean NOT NULL DEFAULT false,
  input_schema jsonb NOT NULL DEFAULT '{}'::jsonb,
  output_schema jsonb NOT NULL DEFAULT '{}'::jsonb,
  config_schema jsonb NOT NULL DEFAULT '{}'::jsonb,
  failure_policy jsonb NOT NULL DEFAULT '{}'::jsonb,
  ports text[] NOT NULL DEFAULT '{}',
  handoffs text[] NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  CHECK (char_length(summary) <= 500)
);
CREATE UNIQUE INDEX workflow_node_definitions_key
  ON workflow_node_definitions (tenant_id, node_key) WHERE deleted_at IS NULL;
CREATE INDEX workflow_node_definitions_tenant
  ON workflow_node_definitions (tenant_id) WHERE deleted_at IS NULL;
CREATE TRIGGER workflow_node_definitions_updated BEFORE UPDATE ON workflow_node_definitions
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE tenant_workflows (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 120),
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'inactive')),
  revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX tenant_workflows_tenant_updated
  ON tenant_workflows (tenant_id, updated_at DESC, id DESC) WHERE deleted_at IS NULL;
CREATE TRIGGER tenant_workflows_updated BEFORE UPDATE ON tenant_workflows
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE workflow_node_instances (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  workflow_id uuid NOT NULL REFERENCES tenant_workflows(id),
  instance_key text NOT NULL CHECK (char_length(instance_key) BETWEEN 1 AND 64),
  node_key text NOT NULL CHECK (node_key ~ '^F([1-9]|1[0-9]|2[0-3])$'),
  config jsonb NOT NULL DEFAULT '{}'::jsonb,
  position_x double precision NOT NULL DEFAULT 0,
  position_y double precision NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX workflow_node_instances_key
  ON workflow_node_instances (tenant_id, workflow_id, instance_key) WHERE deleted_at IS NULL;
CREATE INDEX workflow_node_instances_workflow
  ON workflow_node_instances (tenant_id, workflow_id) WHERE deleted_at IS NULL;
CREATE TRIGGER workflow_node_instances_updated BEFORE UPDATE ON workflow_node_instances
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE workflow_edges (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  workflow_id uuid NOT NULL REFERENCES tenant_workflows(id),
  source_key text NOT NULL,
  target_key text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  CHECK (source_key <> target_key)
);
CREATE UNIQUE INDEX workflow_edges_pair
  ON workflow_edges (tenant_id, workflow_id, source_key, target_key) WHERE deleted_at IS NULL;
CREATE INDEX workflow_edges_workflow
  ON workflow_edges (tenant_id, workflow_id) WHERE deleted_at IS NULL;
CREATE TRIGGER workflow_edges_updated BEFORE UPDATE ON workflow_edges
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE workflow_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  workflow_id uuid NOT NULL REFERENCES tenant_workflows(id),
  idempotency_key text NOT NULL CHECK (char_length(idempotency_key) BETWEEN 1 AND 200),
  status text NOT NULL CHECK (status IN ('running', 'succeeded', 'failed', 'dead_letter')),
  input jsonb NOT NULL DEFAULT '{}'::jsonb,
  output jsonb NOT NULL DEFAULT '{}'::jsonb,
  error text NOT NULL DEFAULT '',
  handoff_target text NOT NULL DEFAULT '',
  requested_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  deleted_at timestamptz,
  CHECK (char_length(error) <= 500)
);
CREATE UNIQUE INDEX workflow_runs_idempotency
  ON workflow_runs (tenant_id, idempotency_key) WHERE deleted_at IS NULL;
CREATE INDEX workflow_runs_workflow
  ON workflow_runs (tenant_id, workflow_id, created_at DESC, id DESC) WHERE deleted_at IS NULL;
CREATE TRIGGER workflow_runs_updated BEFORE UPDATE ON workflow_runs
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE workflow_run_steps (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  run_id uuid NOT NULL REFERENCES workflow_runs(id),
  position integer NOT NULL CHECK (position >= 0),
  instance_key text NOT NULL,
  node_key text NOT NULL,
  status text NOT NULL CHECK (status IN ('succeeded', 'failed', 'dead_letter')),
  attempt integer NOT NULL CHECK (attempt > 0),
  input jsonb NOT NULL DEFAULT '{}'::jsonb,
  output jsonb NOT NULL DEFAULT '{}'::jsonb,
  error text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  deleted_at timestamptz,
  CHECK (char_length(error) <= 500)
);
CREATE INDEX workflow_run_steps_run
  ON workflow_run_steps (tenant_id, run_id, position, attempt) WHERE deleted_at IS NULL;
CREATE TRIGGER workflow_run_steps_updated BEFORE UPDATE ON workflow_run_steps
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
