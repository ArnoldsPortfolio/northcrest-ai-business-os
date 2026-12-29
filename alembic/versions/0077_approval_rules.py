"""Human approvals: quotes can wait for a yes, pending items last 30 days, and a team can set "always allow" rules.

Revision ID: 0077_approval_rules
Revises: 0076_chat_attachment_scan
"""

from alembic import op

revision = "0077_approval_rules"
down_revision = "0076_chat_attachment_scan"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE assistant_actions DROP CONSTRAINT IF EXISTS assistant_actions_kind_check")
    op.execute(
        "ALTER TABLE assistant_actions ADD CONSTRAINT assistant_actions_kind_check "
        "CHECK (kind IN ('add_contact', 'create_meeting', 'create_task', 'send_email', 'create_quote'))"
    )
    op.execute("ALTER TABLE assistant_actions ALTER COLUMN expires_at SET DEFAULT now() + interval '30 days'")
    op.execute(_CREATE)
    op.execute("ALTER TABLE approval_rules ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE approval_rules FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON approval_rules")
    op.execute("CREATE POLICY tenant_isolation ON approval_rules USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON approval_rules TO northcrest_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON approval_rules TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS approval_rules")
    op.execute("DELETE FROM assistant_actions WHERE kind = 'create_quote'")
    op.execute("ALTER TABLE assistant_actions ALTER COLUMN expires_at SET DEFAULT now() + interval '24 hours'")
    op.execute("ALTER TABLE assistant_actions DROP CONSTRAINT IF EXISTS assistant_actions_kind_check")
    kinds = "'add_contact', 'create_meeting', 'create_task', 'send_email'"
    op.execute(f"ALTER TABLE assistant_actions ADD CONSTRAINT assistant_actions_kind_check CHECK (kind IN ({kinds}))")


_CREATE = """
CREATE TABLE approval_rules (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  kind text NOT NULL CHECK (kind IN ('add_contact', 'create_meeting', 'create_task', 'send_email', 'create_quote')),
  max_amount numeric(12, 2) CHECK (max_amount IS NULL OR max_amount BETWEEN 0 AND 5000),
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, kind)
);
"""
