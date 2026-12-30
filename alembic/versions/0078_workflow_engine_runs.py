"""Reusable workflow engine: runs, steps, approvals and a pause switch that survive restarts. Tasks can be assigned by role with an SLA.

Revision ID: 0078_workflow_engine_runs
Revises: 0077_approval_rules
"""

from alembic import op

revision = "0078_workflow_engine_runs"
down_revision = "0077_approval_rules"
branch_labels = None
depends_on = None

_TABLES = ("engine_runs", "engine_steps", "engine_approvals", "engine_switches")


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    op.execute("ALTER TABLE tasks DROP COLUMN IF EXISTS assigned_role, DROP COLUMN IF EXISTS sla_due_at, DROP COLUMN IF EXISTS run_id")
    op.execute("ALTER TABLE tasks DROP COLUMN IF EXISTS step_key, DROP COLUMN IF EXISTS escalation_level")
    op.execute("ALTER TABLE tasks DROP COLUMN IF EXISTS context, DROP COLUMN IF EXISTS idem_key")
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")


_CREATE = """
CREATE TABLE engine_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  workflow_key text NOT NULL CHECK (char_length(workflow_key) BETWEEN 1 AND 80),
  idempotency_key text NOT NULL CHECK (char_length(idempotency_key) BETWEEN 1 AND 300),
  status text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'waiting', 'paused', 'succeeded', 'failed', 'rejected')),
  cursor integer NOT NULL DEFAULT 0 CHECK (cursor >= 0),
  payload jsonb NOT NULL DEFAULT '{}'::jsonb,
  dry_run boolean NOT NULL DEFAULT false,
  error text NOT NULL DEFAULT '' CHECK (char_length(error) <= 500),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX engine_runs_active ON engine_runs (tenant_id, status) WHERE status IN ('running', 'waiting', 'paused');
CREATE TRIGGER engine_runs_updated BEFORE UPDATE ON engine_runs FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE engine_steps (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  run_id uuid NOT NULL REFERENCES engine_runs(id),
  step_key text NOT NULL,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'retrying', 'waiting', 'succeeded', 'failed', 'compensated')),
  attempt integer NOT NULL DEFAULT 0,
  due_at timestamptz,
  output jsonb NOT NULL DEFAULT '{}'::jsonb,
  error text NOT NULL DEFAULT '' CHECK (char_length(error) <= 500),
  approval_id uuid,
  task_id uuid,
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (run_id, step_key)
);
CREATE TRIGGER engine_steps_updated BEFORE UPDATE ON engine_steps FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE engine_approvals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  run_id uuid NOT NULL REFERENCES engine_runs(id),
  step_key text NOT NULL,
  payload jsonb NOT NULL,
  payload_hash text NOT NULL,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'expired', 'superseded')),
  expires_at timestamptz NOT NULL,
  approvers text[] NOT NULL,
  decided_by text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX engine_approvals_pending ON engine_approvals (tenant_id, status, expires_at) WHERE status = 'pending';

CREATE TABLE engine_switches (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  workflow_key text NOT NULL,
  paused boolean NOT NULL DEFAULT false,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, workflow_key)
);

ALTER TABLE tasks
  ADD COLUMN assigned_role text,
  ADD COLUMN sla_due_at timestamptz,
  ADD COLUMN run_id uuid,
  ADD COLUMN step_key text,
  ADD COLUMN escalation_level integer NOT NULL DEFAULT 0,
  ADD COLUMN context jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN idem_key text;
CREATE UNIQUE INDEX tasks_idem ON tasks (tenant_id, idem_key) WHERE idem_key IS NOT NULL;
"""
