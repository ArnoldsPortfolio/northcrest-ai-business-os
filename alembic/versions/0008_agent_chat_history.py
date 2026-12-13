"""History index and title length for per-agent desk chats.

Conversations stay on assistant_threads. This revision follows 0007_agent_catalog.
"""

from alembic import op

revision = "0008_agent_chat_history"
down_revision = "0007_agent_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS assistant_threads_history
        ON assistant_threads (tenant_id, owner_user_id, agent_key, updated_at DESC)
        WHERE deleted_at IS NULL
        """
    )
    op.execute("ALTER TABLE assistant_threads DROP CONSTRAINT IF EXISTS assistant_threads_title_length")
    op.execute("ALTER TABLE assistant_threads ADD CONSTRAINT assistant_threads_title_length CHECK (char_length(title) <= 80)")


def downgrade() -> None:
    op.execute("ALTER TABLE assistant_threads DROP CONSTRAINT IF EXISTS assistant_threads_title_length")
    op.execute("DROP INDEX IF EXISTS assistant_threads_history")
