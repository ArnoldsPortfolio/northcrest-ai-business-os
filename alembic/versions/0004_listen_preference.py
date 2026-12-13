"""Per-user auto-activate preference for the Personal Assistant Agent. Tenant id comes from the session."""

from alembic import op

revision = "0004_listen_preference"
down_revision = "0003_main_assistant"
branch_labels = None
depends_on = None

_TABLE = "assistant_listen_preferences"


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
CREATE TABLE assistant_listen_preferences (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  auto_activate boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, user_id)
);
CREATE INDEX assistant_listen_preferences_user ON assistant_listen_preferences (tenant_id, user_id);
CREATE TRIGGER assistant_listen_preferences_updated BEFORE UPDATE ON assistant_listen_preferences
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
