"""One open Stripe Checkout Session per unpaid invoice.

Revision ID: 0069_invoice_checkout_sessions
Revises: 0068_stripe_event_processing
"""

from alembic import op

revision = "0069_invoice_checkout_sessions"
down_revision = "0068_stripe_event_processing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS invoice_checkout_sessions")


_UPGRADE = """
CREATE TABLE invoice_checkout_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  invoice_id uuid NOT NULL REFERENCES invoices(id),
  generation integer NOT NULL CHECK (generation > 0),
  stripe_session_id text NOT NULL DEFAULT '',
  checkout_url text NOT NULL DEFAULT '',
  amount_cents integer NOT NULL CHECK (amount_cents > 0),
  status text NOT NULL CHECK (status IN ('creating', 'open', 'expired', 'complete')),
  expires_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (invoice_id, generation)
);
CREATE UNIQUE INDEX invoice_checkout_one_live
  ON invoice_checkout_sessions (invoice_id)
  WHERE status IN ('creating', 'open');
CREATE INDEX invoice_checkout_sessions_tenant ON invoice_checkout_sessions (tenant_id, invoice_id);
CREATE TRIGGER invoice_checkout_sessions_updated BEFORE UPDATE ON invoice_checkout_sessions
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE invoice_checkout_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_checkout_sessions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON invoice_checkout_sessions
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON invoice_checkout_sessions TO northcrest_app;
"""
