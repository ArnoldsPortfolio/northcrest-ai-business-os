"""Dispatch on Postgres: what the scorer needs to know about each technician and job. Appointments may lose their technician when a job is un-assigned.

Revision ID: 0080_dispatch_live
Revises: 0079_booking_live
"""

from alembic import op

revision = "0080_dispatch_live"
down_revision = "0079_booking_live"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE technicians
          ADD COLUMN licenses text[] NOT NULL DEFAULT '{}',
          ADD COLUMN zones text[] NOT NULL DEFAULT '{}',
          ADD COLUMN zone text NOT NULL DEFAULT '',
          ADD COLUMN level text NOT NULL DEFAULT 'tech' CHECK (level IN ('lead', 'tech', 'trainee')),
          ADD COLUMN supervisor_id uuid,
          ADD COLUMN on_shift boolean NOT NULL DEFAULT true,
          ADD COLUMN shift_end timestamptz,
          ADD COLUMN gps_zone text NOT NULL DEFAULT '',
          ADD COLUMN gps_confidence numeric(3, 2) NOT NULL DEFAULT 0,
          ADD COLUMN gps_at timestamptz,
          ADD COLUMN equipment text[] NOT NULL DEFAULT '{}'
        """
    )
    op.execute(
        """
        ALTER TABLE jobs
          ADD COLUMN service text NOT NULL DEFAULT '',
          ADD COLUMN skill text NOT NULL DEFAULT '',
          ADD COLUMN license text NOT NULL DEFAULT '',
          ADD COLUMN zone text NOT NULL DEFAULT '',
          ADD COLUMN trainee_ok boolean NOT NULL DEFAULT false,
          ADD COLUMN requires_equipment text NOT NULL DEFAULT '',
          ADD COLUMN flags text[] NOT NULL DEFAULT '{}',
          ADD COLUMN extra_tech_ids uuid[] NOT NULL DEFAULT '{}',
          ADD COLUMN checked_in_at timestamptz
        """
    )
    op.execute("ALTER TABLE appointments ALTER COLUMN technician_id DROP NOT NULL")


def downgrade() -> None:
    op.execute("DELETE FROM appointments WHERE technician_id IS NULL")
    op.execute("ALTER TABLE appointments ALTER COLUMN technician_id SET NOT NULL")
    op.execute(
        "ALTER TABLE jobs DROP COLUMN IF EXISTS service, DROP COLUMN IF EXISTS skill, DROP COLUMN IF EXISTS license, DROP COLUMN IF EXISTS zone, "
        "DROP COLUMN IF EXISTS trainee_ok, DROP COLUMN IF EXISTS requires_equipment, DROP COLUMN IF EXISTS flags, "
        "DROP COLUMN IF EXISTS extra_tech_ids, DROP COLUMN IF EXISTS checked_in_at"
    )
    op.execute(
        "ALTER TABLE technicians DROP COLUMN IF EXISTS licenses, DROP COLUMN IF EXISTS zones, DROP COLUMN IF EXISTS zone, DROP COLUMN IF EXISTS level, "
        "DROP COLUMN IF EXISTS supervisor_id, DROP COLUMN IF EXISTS on_shift, DROP COLUMN IF EXISTS shift_end, DROP COLUMN IF EXISTS gps_zone, "
        "DROP COLUMN IF EXISTS gps_confidence, DROP COLUMN IF EXISTS gps_at, DROP COLUMN IF EXISTS equipment"
    )
