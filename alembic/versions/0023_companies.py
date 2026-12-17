"""Companies for the Sales Companies page. A company has one primary contact."""

from alembic import op

revision = "0023_companies"
down_revision = "0022_assistant_actions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_CREATE)
    op.execute("ALTER TABLE companies ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE companies FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON companies")
    op.execute("CREATE POLICY tenant_isolation ON companies USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON companies TO northcrest_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON companies TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS companies")


_CREATE = """
CREATE TABLE companies (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 160),
  industry text NOT NULL DEFAULT '',
  city text NOT NULL DEFAULT '',
  stage text NOT NULL DEFAULT 'New',
  deal_value numeric(14, 2),
  primary_contact_id uuid REFERENCES contacts(id),
  notes text NOT NULL DEFAULT '',
  last_contacted_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX companies_name_live ON companies (tenant_id, lower(name)) WHERE deleted_at IS NULL;
CREATE TRIGGER companies_updated BEFORE UPDATE ON companies
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
