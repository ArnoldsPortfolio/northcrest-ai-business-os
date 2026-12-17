"""phone receptionist: per-company call settings and a log of calls

Revision ID: 0038_phone_receptionist
Revises: 0037_online_payments
"""

from alembic import op

revision = "0038_phone_receptionist"
down_revision = "0037_online_payments"
branch_labels = None
depends_on = None

_TABLES = ("voice_settings", "call_logs")


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE voice_settings (
  tenant_id uuid PRIMARY KEY REFERENCES tenants(id),
  enabled boolean NOT NULL DEFAULT false,
  transfer_number text NOT NULL DEFAULT '',
  open_start time NOT NULL DEFAULT '08:00',
  open_end time NOT NULL DEFAULT '18:00',
  open_days text NOT NULL DEFAULT '1,2,3,4,5',
  greeting text NOT NULL DEFAULT '',
  after_hours_message text NOT NULL DEFAULT '',
  emergency_words text NOT NULL DEFAULT 'gas leak,smell gas,smoke,fire,flood,flooding,burst pipe,carbon monoxide,no heat,sparking',
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE call_logs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  call_sid text NOT NULL,
  from_number text NOT NULL DEFAULT '',
  to_number text NOT NULL DEFAULT '',
  after_hours boolean NOT NULL DEFAULT false,
  step integer NOT NULL DEFAULT 0,
  misses integer NOT NULL DEFAULT 0,
  answers jsonb NOT NULL DEFAULT '[]'::jsonb,
  outcome text NOT NULL DEFAULT 'started' CHECK (outcome IN ('started', 'lead_saved', 'transferred', 'no_details', 'abandoned')),
  urgent boolean NOT NULL DEFAULT false,
  lead_id uuid,
  duration_seconds integer,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX call_logs_sid ON call_logs (call_sid);
CREATE INDEX call_logs_recent ON call_logs (tenant_id, created_at DESC);
"""
    )
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
