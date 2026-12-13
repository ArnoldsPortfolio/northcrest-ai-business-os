"""Agent key on assistant threads, and which department agents a tenant has turned on."""

from alembic import op

revision = "0007_agent_catalog"
down_revision = "0006_governance"
branch_labels = None
depends_on = None

_ACCESS = "assistant_department_access"


def upgrade() -> None:
    op.execute("ALTER TABLE assistant_threads ADD COLUMN IF NOT EXISTS agent_key text NOT NULL DEFAULT 'personal-assistant'")
    op.execute(
        "CREATE INDEX IF NOT EXISTS assistant_threads_agent ON assistant_threads (tenant_id, owner_user_id, agent_key) WHERE deleted_at IS NULL"
    )
    op.execute(_CREATE)
    op.execute(f"ALTER TABLE {_ACCESS} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_ACCESS} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {_ACCESS}")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {_ACCESS} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_ACCESS} TO northcrest_app, northcrest_worker")


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {_ACCESS}")
    op.execute("DROP INDEX IF EXISTS assistant_threads_agent")
    op.execute("ALTER TABLE assistant_threads DROP COLUMN IF EXISTS agent_key")


_CREATE = """
CREATE TABLE assistant_department_access (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  department_key text NOT NULL,
  enabled boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, department_key)
);
CREATE TRIGGER assistant_department_access_updated BEFORE UPDATE ON assistant_department_access
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
