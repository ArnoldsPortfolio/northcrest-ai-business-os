"""Owner tasks and the actions the Personal Assistant proposes. An action runs only after the owner confirms it."""

from alembic import op

revision = "0022_assistant_actions"
down_revision = "0021_agent_personality"
branch_labels = None
depends_on = None

_TABLES = ("tasks", "assistant_actions")


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS assistant_actions")
    op.execute("DROP TABLE IF EXISTS tasks")


_CREATE = """
CREATE TABLE tasks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
  due_at timestamptz,
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
  contact_id uuid,
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX tasks_tenant_open ON tasks (tenant_id, status, due_at) WHERE deleted_at IS NULL;
CREATE TRIGGER tasks_updated BEFORE UPDATE ON tasks
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE assistant_actions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  thread_id uuid,
  kind text NOT NULL CHECK (kind IN ('add_contact', 'create_meeting', 'create_task', 'send_email')),
  args jsonb NOT NULL,
  summary text NOT NULL,
  status text NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'done', 'failed', 'cancelled')),
  result jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX assistant_actions_thread ON assistant_actions (tenant_id, thread_id, created_at DESC);
CREATE TRIGGER assistant_actions_updated BEFORE UPDATE ON assistant_actions
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
