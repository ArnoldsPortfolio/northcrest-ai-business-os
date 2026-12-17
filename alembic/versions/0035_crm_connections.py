"""one-click CRM connections: sealed OAuth tokens per tenant

Revision ID: 0035_crm_connections
Revises: 0034_import_undo
"""

from alembic import op

revision = "0035_crm_connections"
down_revision = "0034_import_undo"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE crm_connections (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  provider text NOT NULL CHECK (provider IN ('hubspot')),
  access_token text NOT NULL,
  refresh_token text NOT NULL DEFAULT '',
  expires_at timestamptz,
  label text NOT NULL DEFAULT '',
  connected_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX crm_connections_live ON crm_connections (tenant_id, provider) WHERE deleted_at IS NULL;
ALTER TABLE crm_connections ENABLE ROW LEVEL SECURITY;
ALTER TABLE crm_connections FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON crm_connections USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON crm_connections TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON crm_connections TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS crm_connections")
