"""online payments: a private pay token on each invoice and a provider id on each payment

Revision ID: 0037_online_payments
Revises: 0036_device_tokens
"""

from alembic import op

revision = "0037_online_payments"
down_revision = "0036_device_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE invoices ADD COLUMN pay_token text;
CREATE UNIQUE INDEX invoices_pay_token ON invoices (pay_token) WHERE pay_token IS NOT NULL;
ALTER TABLE payments ADD COLUMN external_id text;
CREATE UNIQUE INDEX payments_external_id ON payments (external_id) WHERE external_id IS NOT NULL;

-- A customer opens the pay link with no session. The token finds the invoice; only ids and the amount owed come back.
CREATE FUNCTION app_resolve_pay_token(p_token text)
RETURNS TABLE (tenant_id uuid, invoice_id uuid)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id, id FROM invoices WHERE p_token <> '' AND pay_token = p_token AND deleted_at IS NULL
$$;
REVOKE ALL ON FUNCTION app_resolve_pay_token(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_resolve_pay_token(text) TO northcrest_app;
"""
    )


def downgrade() -> None:
    op.execute(
        """
DROP FUNCTION IF EXISTS app_resolve_pay_token(text);
DROP INDEX IF EXISTS payments_external_id;
ALTER TABLE payments DROP COLUMN IF EXISTS external_id;
DROP INDEX IF EXISTS invoices_pay_token;
ALTER TABLE invoices DROP COLUMN IF EXISTS pay_token;
"""
    )
