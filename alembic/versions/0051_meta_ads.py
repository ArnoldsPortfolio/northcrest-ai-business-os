"""Meta ads: a connection kind, a daily campaign table, and a spend origin for rows that came from Meta

Revision ID: 0051_meta_ads
Revises: 0050_mail_imap
"""

from alembic import op

revision = "0051_meta_ads"
down_revision = "0050_mail_imap"
branch_labels = None
depends_on = None

OLD = "('hubspot', 'salesforce', 'jobber', 'quickbooks', 'plaid')"
NEW = "('hubspot', 'salesforce', 'jobber', 'quickbooks', 'plaid', 'meta_ads')"


def upgrade() -> None:
    op.execute(
        f"""
ALTER TABLE crm_connections DROP CONSTRAINT IF EXISTS crm_connections_provider_check;
ALTER TABLE crm_connections ADD CONSTRAINT crm_connections_provider_check CHECK (provider IN {NEW});
ALTER TABLE marketing_spend DROP CONSTRAINT IF EXISTS marketing_spend_origin_check;
ALTER TABLE marketing_spend ADD CONSTRAINT marketing_spend_origin_check CHECK (origin IN ('manual', 'csv', 'meta'));
CREATE TABLE ad_metrics (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  platform text NOT NULL CHECK (platform IN ('meta')),
  campaign_id text NOT NULL,
  campaign_name text NOT NULL DEFAULT '',
  day date NOT NULL,
  spend numeric(14, 2) NOT NULL DEFAULT 0 CHECK (spend >= 0),
  impressions bigint NOT NULL DEFAULT 0,
  clicks bigint NOT NULL DEFAULT 0,
  leads integer NOT NULL DEFAULT 0,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX ad_metrics_day ON ad_metrics (tenant_id, platform, campaign_id, day);
ALTER TABLE ad_metrics ENABLE ROW LEVEL SECURITY;
ALTER TABLE ad_metrics FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON ad_metrics USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON ad_metrics TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ad_metrics TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute(
        f"""
DROP TABLE IF EXISTS ad_metrics;
DELETE FROM marketing_spend WHERE origin = 'meta';
ALTER TABLE marketing_spend DROP CONSTRAINT IF EXISTS marketing_spend_origin_check;
ALTER TABLE marketing_spend ADD CONSTRAINT marketing_spend_origin_check CHECK (origin IN ('manual', 'csv'));
DELETE FROM crm_connections WHERE provider = 'meta_ads';
ALTER TABLE crm_connections DROP CONSTRAINT IF EXISTS crm_connections_provider_check;
ALTER TABLE crm_connections ADD CONSTRAINT crm_connections_provider_check CHECK (provider IN {OLD});
"""
    )
