"""tag imported rows with their import batch so an import can be undone

Revision ID: 0034_import_undo
Revises: 0033_lead_intake_texting
"""

from alembic import op

revision = "0034_import_undo"
down_revision = "0033_lead_intake_texting"
branch_labels = None
depends_on = None

_TABLES = ("contacts", "leads", "appointments")


def upgrade() -> None:
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS import_batch_id uuid")
        op.execute(f"CREATE INDEX IF NOT EXISTS {table}_import_batch ON {table} (import_batch_id) WHERE import_batch_id IS NOT NULL")
    op.execute("ALTER TABLE import_batches DROP CONSTRAINT IF EXISTS import_batches_status_check")
    op.execute("ALTER TABLE import_batches ADD CONSTRAINT import_batches_status_check CHECK (status IN ('dry_run', 'committed', 'rejected', 'undone'))")


def downgrade() -> None:
    op.execute("UPDATE import_batches SET status = 'rejected' WHERE status = 'undone'")
    op.execute("ALTER TABLE import_batches DROP CONSTRAINT IF EXISTS import_batches_status_check")
    op.execute("ALTER TABLE import_batches ADD CONSTRAINT import_batches_status_check CHECK (status IN ('dry_run', 'committed', 'rejected'))")
    for table in _TABLES:
        op.execute(f"DROP INDEX IF EXISTS {table}_import_batch")
        op.execute(f"ALTER TABLE {table} DROP COLUMN IF EXISTS import_batch_id")
