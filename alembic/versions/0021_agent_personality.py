"""Per-tenant personality for the three desk agents. Tenant id comes from the session."""

from alembic import op

revision = "0021_agent_personality"
down_revision = "0020_team_access"
branch_labels = None
depends_on = None

_TABLE = "agent_personalities"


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
CREATE TABLE agent_personalities (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  agent_key text NOT NULL,
  name text NOT NULL,
  role_summary text NOT NULL,
  tone_traits text[] NOT NULL,
  formality smallint NOT NULL CHECK (formality BETWEEN 1 AND 5),
  verbosity smallint NOT NULL CHECK (verbosity BETWEEN 1 AND 5),
  energy smallint NOT NULL CHECK (energy BETWEEN 1 AND 5),
  greeting text NOT NULL,
  do_list text[] NOT NULL,
  dont_list text[] NOT NULL,
  escalation_style text NOT NULL,
  sample_lines text[] NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, agent_key),
  CHECK (cardinality(tone_traits) BETWEEN 3 AND 5)
);
CREATE TRIGGER agent_personalities_updated BEFORE UPDATE ON agent_personalities
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
