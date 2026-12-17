"""more connections: Salesforce, Jobber, QuickBooks, Plaid; extra details per connection; QuickBooks ids on invoices

Revision ID: 0039_more_connections
Revises: 0038_phone_receptionist
"""

from alembic import op

revision = "0039_more_connections"
down_revision = "0038_phone_receptionist"
branch_labels = None
depends_on = None

NAMES = "('hubspot', 'salesforce', 'jobber', 'quickbooks', 'plaid')"


def upgrade() -> None:
    op.execute(
        f"""
ALTER TABLE crm_connections DROP CONSTRAINT IF EXISTS crm_connections_provider_check;
ALTER TABLE crm_connections ADD CONSTRAINT crm_connections_provider_check CHECK (provider IN {NAMES});
ALTER TABLE crm_connections ADD COLUMN meta jsonb NOT NULL DEFAULT '{{}}'::jsonb;
ALTER TABLE invoices ADD COLUMN quickbooks_id text, ADD COLUMN quickbooks_paid boolean NOT NULL DEFAULT false;
"""
    )


def downgrade() -> None:
    op.execute(
        """
ALTER TABLE invoices DROP COLUMN IF EXISTS quickbooks_paid, DROP COLUMN IF EXISTS quickbooks_id;
ALTER TABLE crm_connections DROP COLUMN IF EXISTS meta;
ALTER TABLE crm_connections DROP CONSTRAINT IF EXISTS crm_connections_provider_check;
ALTER TABLE crm_connections ADD CONSTRAINT crm_connections_provider_check CHECK (provider IN ('hubspot'));
"""
    )
