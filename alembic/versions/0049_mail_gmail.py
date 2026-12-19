"""Gmail connection: sealed tokens on the mail account, ids that tie our rows to Gmail's

Revision ID: 0049_mail_gmail
Revises: 0048_mail_phase4
"""

from alembic import op

revision = "0049_mail_gmail"
down_revision = "0048_mail_phase4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mail_accounts
          ADD COLUMN access_token text NOT NULL DEFAULT '',
          ADD COLUMN refresh_token text NOT NULL DEFAULT '',
          ADD COLUMN token_expires_at timestamptz,
          ADD COLUMN connected_by uuid REFERENCES users(id),
          ADD COLUMN disconnected_at timestamptz;
        ALTER TABLE mail_threads
          ADD COLUMN external_id text,
          ADD COLUMN external_version text;
        CREATE UNIQUE INDEX mail_threads_external ON mail_threads (account_id, external_id) WHERE external_id IS NOT NULL;
        ALTER TABLE mail_messages
          ADD COLUMN external_id text,
          ADD COLUMN rfc_message_id text;
        CREATE UNIQUE INDEX mail_messages_external ON mail_messages (thread_id, external_id) WHERE external_id IS NOT NULL;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS mail_messages_external;
        ALTER TABLE mail_messages DROP COLUMN IF EXISTS rfc_message_id, DROP COLUMN IF EXISTS external_id;
        DROP INDEX IF EXISTS mail_threads_external;
        ALTER TABLE mail_threads DROP COLUMN IF EXISTS external_version, DROP COLUMN IF EXISTS external_id;
        ALTER TABLE mail_accounts
          DROP COLUMN IF EXISTS disconnected_at, DROP COLUMN IF EXISTS connected_by,
          DROP COLUMN IF EXISTS token_expires_at, DROP COLUMN IF EXISTS refresh_token, DROP COLUMN IF EXISTS access_token;
        """
    )
