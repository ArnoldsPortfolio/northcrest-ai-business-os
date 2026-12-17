"""vendors: suppliers and contracts the owner tracks

Revision ID: 0025_vendors
Revises: 0024_action_log
"""

from alembic import op

revision = "0025_vendors"
down_revision = "0024_action_log"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE vendors (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 120),
  category text NOT NULL DEFAULT '',
  contact_email text NOT NULL DEFAULT '',
  monthly_cost numeric(14, 2) NOT NULL DEFAULT 0 CHECK (monthly_cost >= 0),
  contract_end date,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'ended')),
  notes text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX vendors_tenant ON vendors (tenant_id, contract_end) WHERE deleted_at IS NULL;
CREATE TRIGGER vendors_updated BEFORE UPDATE ON vendors FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE vendors ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON vendors;
CREATE POLICY tenant_isolation ON vendors USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON vendors TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON vendors TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS vendors")
