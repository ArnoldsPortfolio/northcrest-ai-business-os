"""Invoices on Postgres: the full invoice travels with its row, a new version points at the old one, and a vendor has a bank reference.

Revision ID: 0083_invoice_live
Revises: 0082_estimate_live
"""

from alembic import op

revision = "0083_invoice_live"
down_revision = "0082_estimate_live"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE invoices ADD COLUMN doc jsonb NOT NULL DEFAULT '{}'")
    op.execute("ALTER TABLE invoices ADD COLUMN version integer NOT NULL DEFAULT 1")
    op.execute("ALTER TABLE invoices ADD COLUMN supersedes uuid REFERENCES invoices (id)")
    op.execute("ALTER TABLE vendors ADD COLUMN bank_account_ref text NOT NULL DEFAULT ''")


def downgrade() -> None:
    op.execute("ALTER TABLE vendors DROP COLUMN IF EXISTS bank_account_ref")
    for column in ("supersedes", "version", "doc"):
        op.execute(f"ALTER TABLE invoices DROP COLUMN IF EXISTS {column}")
