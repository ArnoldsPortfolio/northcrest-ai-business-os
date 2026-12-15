"""Widen knowledge embeddings. A missing extension or a refused ALTER must not stop boot."""

from alembic import op

revision = "0014_embedding_dimensions"
down_revision = "0013_knowledge_vectors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            CREATE EXTENSION IF NOT EXISTS vector;
            ALTER TABLE knowledge_chunks DROP COLUMN embedding;
            ALTER TABLE knowledge_chunks ADD COLUMN embedding vector(1536);
        EXCEPTION
            WHEN OTHERS THEN
                RAISE NOTICE 'embedding width left unchanged: %', SQLERRM;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            ALTER TABLE knowledge_chunks DROP COLUMN embedding;
            ALTER TABLE knowledge_chunks ADD COLUMN embedding vector(32);
        EXCEPTION
            WHEN OTHERS THEN
                RAISE NOTICE 'embedding width left unchanged: %', SQLERRM;
        END $$;
        """
    )
