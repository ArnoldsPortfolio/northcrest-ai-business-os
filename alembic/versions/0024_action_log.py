"""One ledger row for every action an agent runs, is refused, or asks the owner to approve."""

from alembic import op

revision = "0024_action_log"
down_revision = "0023_companies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_CREATE)
    op.execute("ALTER TABLE action_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE action_log FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON action_log")
    op.execute("CREATE POLICY tenant_isolation ON action_log USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
    op.execute("GRANT SELECT, INSERT, UPDATE ON action_log TO northcrest_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON action_log TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS action_log")


_CREATE = """
CREATE TABLE action_log (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  request_id uuid NOT NULL DEFAULT gen_random_uuid(),
  thread_id uuid,
  agent_key text NOT NULL DEFAULT '',
  tool text NOT NULL,
  level integer NOT NULL CHECK (level BETWEEN 1 AND 4),
  approval text NOT NULL CHECK (approval IN ('not_required', 'owner_request', 'card', 'blocked')),
  summary text NOT NULL DEFAULT '',
  args jsonb NOT NULL DEFAULT '{}'::jsonb,
  state text NOT NULL CHECK (state IN (
    'created', 'queued', 'running', 'awaiting_approval', 'approved', 'rejected',
    'completed', 'failed', 'partial', 'canceled', 'expired'
  )),
  result jsonb NOT NULL DEFAULT '{}'::jsonb,
  error text NOT NULL DEFAULT '',
  actor_user_id uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz
);
CREATE INDEX action_log_tenant_time ON action_log (tenant_id, created_at DESC);
"""
