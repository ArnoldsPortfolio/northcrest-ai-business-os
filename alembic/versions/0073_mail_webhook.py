"""Inbound email webhook: a mail account that receives mail posted to a key-protected URL

Revision ID: 0073_mail_webhook
Revises: 0072_receptionist_engine
"""

from alembic import op

revision = "0073_mail_webhook"
down_revision = "0072_receptionist_engine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mail_accounts DROP CONSTRAINT IF EXISTS mail_accounts_provider_check;
        ALTER TABLE mail_accounts ADD CONSTRAINT mail_accounts_provider_check
          CHECK (provider IN ('sample', 'gmail', 'outlook', 'imap', 'webhook'));
        ALTER TABLE mail_accounts
          ADD COLUMN webhook_key_hash text,
          ADD COLUMN webhook_key_hint text NOT NULL DEFAULT '';
        CREATE UNIQUE INDEX mail_accounts_webhook_key ON mail_accounts (webhook_key_hash) WHERE webhook_key_hash IS NOT NULL;

        CREATE OR REPLACE FUNCTION app_resolve_mail_key(p_hash text)
        RETURNS TABLE (account_id uuid, tenant_id uuid)
        LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
          SELECT id, tenant_id FROM mail_accounts
          WHERE webhook_key_hash = p_hash AND provider = 'webhook' AND disconnected_at IS NULL AND deleted_at IS NULL
        $$;
        REVOKE ALL ON FUNCTION app_resolve_mail_key(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION app_resolve_mail_key(text) TO northcrest_app;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP FUNCTION IF EXISTS app_resolve_mail_key(text);
        DROP INDEX IF EXISTS mail_accounts_webhook_key;
        ALTER TABLE mail_accounts DROP COLUMN IF EXISTS webhook_key_hint, DROP COLUMN IF EXISTS webhook_key_hash;
        DELETE FROM mail_accounts WHERE provider = 'webhook';
        ALTER TABLE mail_accounts DROP CONSTRAINT IF EXISTS mail_accounts_provider_check;
        ALTER TABLE mail_accounts ADD CONSTRAINT mail_accounts_provider_check CHECK (provider IN ('sample', 'gmail', 'outlook', 'imap'));
        """
    )
