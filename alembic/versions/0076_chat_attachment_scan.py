"""Chat attachments: record the virus check result for each file.

Revision ID: 0076_chat_attachment_scan
Revises: 0075_chat_attachments
"""

from alembic import op

revision = "0076_chat_attachment_scan"
down_revision = "0075_chat_attachments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE chat_attachments ADD COLUMN scan_status text NOT NULL DEFAULT 'unscanned' CHECK (scan_status IN ('clean', 'unscanned'))")


def downgrade() -> None:
    op.execute("ALTER TABLE chat_attachments DROP COLUMN IF EXISTS scan_status")
