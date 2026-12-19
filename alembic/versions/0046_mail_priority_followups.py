"""Email priority and follow-ups: manual priority, important contacts

Revision ID: 0046_mail_priority_followups
Revises: 0045_mail_dashboard
"""

from alembic import op

revision = "0046_mail_priority_followups"
down_revision = "0045_mail_dashboard"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE mail_threads ADD COLUMN priority_manual boolean NOT NULL DEFAULT false")
    op.execute(
        """
        CREATE TABLE mail_contacts (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          email text NOT NULL CHECK (char_length(email) BETWEEN 3 AND 200),
          important boolean NOT NULL DEFAULT false,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE UNIQUE INDEX mail_contacts_email ON mail_contacts (tenant_id, lower(email))")
    op.execute("ALTER TABLE mail_contacts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE mail_contacts FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY tenant_isolation ON mail_contacts USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON mail_contacts TO northcrest_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON mail_contacts TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS mail_contacts")
    op.execute("ALTER TABLE mail_threads DROP COLUMN IF EXISTS priority_manual")
