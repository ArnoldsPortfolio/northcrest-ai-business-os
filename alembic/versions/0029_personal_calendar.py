"""personal calendar entries: a meeting row can be private to the person who made it

Revision ID: 0029_personal_calendar
Revises: 0028_approval_binding
"""

from alembic import op

revision = "0029_personal_calendar"
down_revision = "0028_approval_binding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE team_meetings ADD COLUMN calendar text NOT NULL DEFAULT 'team' CHECK (calendar IN ('team', 'personal'))")


def downgrade() -> None:
    op.execute("ALTER TABLE team_meetings DROP COLUMN IF EXISTS calendar")
