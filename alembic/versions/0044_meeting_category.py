"""calendar entries get a category (meeting, call, site visit, follow-up, personal, other)

Revision ID: 0044_meeting_category
Revises: 0043_application_company
"""

from alembic import op

revision = "0044_meeting_category"
down_revision = "0043_application_company"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE team_meetings ADD COLUMN category text NOT NULL DEFAULT '' CHECK (char_length(category) <= 40)")


def downgrade() -> None:
    op.execute("ALTER TABLE team_meetings DROP COLUMN IF EXISTS category")
