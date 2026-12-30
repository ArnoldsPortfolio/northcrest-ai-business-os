"""Booking on Postgres: hold expiry on appointments, and a queue of reminder texts the worker sends when they are due.

Revision ID: 0079_booking_live
Revises: 0078_workflow_engine_runs
"""

from alembic import op

revision = "0079_booking_live"
down_revision = "0078_workflow_engine_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE appointments ADD COLUMN hold_until timestamptz, ADD COLUMN hold_run_id text")
    op.execute("CREATE INDEX appointments_hold_run ON appointments (tenant_id, hold_run_id) WHERE hold_run_id IS NOT NULL")
    op.execute(_REMINDERS)
    op.execute("ALTER TABLE booking_reminders ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE booking_reminders FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON booking_reminders")
    op.execute("CREATE POLICY tenant_isolation ON booking_reminders USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON booking_reminders TO northcrest_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON booking_reminders TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS booking_reminders")
    op.execute("DROP INDEX IF EXISTS appointments_hold_run")
    op.execute("ALTER TABLE appointments DROP COLUMN IF EXISTS hold_until, DROP COLUMN IF EXISTS hold_run_id")


_REMINDERS = """
CREATE TABLE booking_reminders (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  run_id text NOT NULL,
  slot_id text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('48h', '2h')),
  phone text NOT NULL,
  body text NOT NULL CHECK (char_length(body) <= 600),
  due_at timestamptz NOT NULL,
  sent_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, run_id, kind)
);
CREATE INDEX booking_reminders_due ON booking_reminders (tenant_id, due_at) WHERE sent_at IS NULL;
"""
