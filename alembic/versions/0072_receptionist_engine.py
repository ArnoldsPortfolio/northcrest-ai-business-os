"""Per-company choice of phone receptionist engine. Everyone stays on the Gather script until an owner or admin moves them.

Revision ID: 0072_receptionist_engine
Revises: 0071_receptionist_call_transfers
"""

from alembic import op

revision = "0072_receptionist_engine"
down_revision = "0071_receptionist_call_transfers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE voice_settings ADD COLUMN engine text NOT NULL DEFAULT 'gather' CHECK (engine IN ('gather', 'cascade'))")


def downgrade() -> None:
    op.execute("ALTER TABLE voice_settings DROP COLUMN engine")
