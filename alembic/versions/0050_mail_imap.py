"""IMAP/SMTP mailboxes: server settings and a sealed password on the mail account

Revision ID: 0050_mail_imap
Revises: 0049_mail_gmail
"""

from alembic import op

revision = "0050_mail_imap"
down_revision = "0049_mail_gmail"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mail_accounts
          ADD COLUMN server_settings jsonb NOT NULL DEFAULT '{}'::jsonb,
          ADD COLUMN password text NOT NULL DEFAULT '';
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE mail_accounts DROP COLUMN IF EXISTS password, DROP COLUMN IF EXISTS server_settings;")
