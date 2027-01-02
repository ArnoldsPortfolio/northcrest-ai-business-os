"""Estimates on Postgres: the full estimate (options, deposit, link) travels with its quote, and the price book is versioned per company.

Revision ID: 0082_estimate_live
Revises: 0081_job_execution_live
"""

from alembic import op

revision = "0082_estimate_live"
down_revision = "0081_job_execution_live"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE quotes
          ADD COLUMN doc jsonb NOT NULL DEFAULT '{}',
          ADD COLUMN version integer NOT NULL DEFAULT 1,
          ADD COLUMN supersedes uuid REFERENCES quotes (id),
          ADD COLUMN valid_until timestamptz,
          ADD COLUMN book_version integer
        """
    )
    op.execute("CREATE INDEX quotes_open_validity ON quotes (tenant_id, valid_until) WHERE status IN ('sent', 'opened')")
    op.execute(
        """
        CREATE TABLE price_books (
          tenant_id uuid NOT NULL REFERENCES tenants (id),
          version integer NOT NULL,
          data jsonb NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, version)
        )
        """
    )
    op.execute("ALTER TABLE price_books ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE price_books FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY tenant_isolation ON price_books USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
    op.execute("GRANT SELECT, INSERT ON price_books TO northcrest_app")
    op.execute("GRANT SELECT, INSERT ON price_books TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS price_books")
    op.execute("DROP INDEX IF EXISTS quotes_open_validity")
    for column in ("book_version", "valid_until", "supersedes", "version", "doc"):
        op.execute(f"ALTER TABLE quotes DROP COLUMN IF EXISTS {column}")
