"""briefing email: who wants the briefing by email, and which briefings were sent

Revision ID: 0027_briefing_email
Revises: 0026_briefings
"""

from alembic import op

revision = "0027_briefing_email"
down_revision = "0026_briefings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE briefings ADD COLUMN emailed_at timestamptz;
GRANT UPDATE (emailed_at) ON briefings TO northcrest_worker;

CREATE TABLE briefing_email_optin (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, user_id)
);
ALTER TABLE briefing_email_optin ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON briefing_email_optin;
CREATE POLICY tenant_isolation ON briefing_email_optin USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, DELETE ON briefing_email_optin TO northcrest_app;
GRANT SELECT ON briefing_email_optin TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS briefing_email_optin")
    op.execute("ALTER TABLE briefings DROP COLUMN IF EXISTS emailed_at")
