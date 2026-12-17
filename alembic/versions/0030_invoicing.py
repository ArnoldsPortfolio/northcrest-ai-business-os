"""invoice dashboard: richer customer invoices, supplier invoices, purchase orders, an event trail, recurring invoices, and settings

Revision ID: 0030_invoicing
Revises: 0029_personal_calendar
"""

from alembic import op

revision = "0030_invoicing"
down_revision = "0029_personal_calendar"
branch_labels = None
depends_on = None

_TABLES = ("supplier_invoices", "spend_records", "invoice_events", "recurring_invoices", "invoice_settings")


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE invoices
  ADD COLUMN number text,
  ADD COLUMN title text NOT NULL DEFAULT '',
  ADD COLUMN issued_on date,
  ADD COLUMN sent_at timestamptz,
  ADD COLUMN viewed_at timestamptz,
  ADD COLUMN paid_at timestamptz,
  ADD COLUMN quote_id uuid,
  ADD COLUMN recurring_id uuid,
  ADD COLUMN owner_user_id uuid,
  ADD COLUMN pay_link text,
  ADD COLUMN dispute_reason text,
  ADD COLUMN reminders_on boolean NOT NULL DEFAULT true,
  ADD COLUMN last_reminder_at timestamptz,
  ADD COLUMN reminder_count integer NOT NULL DEFAULT 0;
ALTER TABLE payments
  ADD COLUMN received_on date,
  ADD COLUMN method text NOT NULL DEFAULT '',
  ADD COLUMN kind text NOT NULL DEFAULT 'payment',
  ADD COLUMN note text NOT NULL DEFAULT '';

CREATE TABLE spend_records (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  kind text NOT NULL CHECK (kind IN ('purchase_order', 'expense')),
  supplier_name text NOT NULL,
  number text NOT NULL DEFAULT '',
  amount numeric(14, 2) NOT NULL CHECK (amount >= 0),
  spent_on date NOT NULL DEFAULT CURRENT_DATE,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX spend_records_tenant ON spend_records (tenant_id, supplier_name) WHERE deleted_at IS NULL;

CREATE TABLE supplier_invoices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  supplier_name text NOT NULL DEFAULT '',
  number text NOT NULL DEFAULT '',
  amount numeric(14, 2) NOT NULL DEFAULT 0 CHECK (amount >= 0),
  due_on date,
  received_on date NOT NULL DEFAULT CURRENT_DATE,
  status text NOT NULL DEFAULT 'received'
    CHECK (status IN ('received', 'awaiting_approval', 'scheduled', 'paid', 'blocked')),
  source text NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'upload', 'email')),
  approver_user_id uuid,
  approved_at timestamptz,
  approved_by uuid,
  scheduled_for date,
  paid_on date,
  po_number text NOT NULL DEFAULT '',
  spend_record_id uuid REFERENCES spend_records(id),
  block_reason text NOT NULL DEFAULT '',
  cleared_flags text[] NOT NULL DEFAULT '{}',
  notes text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX supplier_invoices_tenant ON supplier_invoices (tenant_id, status, due_on) WHERE deleted_at IS NULL;

CREATE TABLE invoice_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  subject_kind text NOT NULL CHECK (subject_kind IN ('customer', 'supplier', 'payment')),
  subject_id uuid NOT NULL,
  event text NOT NULL,
  detail text NOT NULL DEFAULT '',
  actor_user_id uuid,
  automated boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX invoice_events_subject ON invoice_events (tenant_id, subject_id, created_at DESC);

CREATE TABLE recurring_invoices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid NOT NULL,
  title text NOT NULL,
  amount numeric(14, 2) NOT NULL CHECK (amount > 0),
  cadence text NOT NULL CHECK (cadence IN ('weekly', 'monthly', 'quarterly')),
  next_on date NOT NULL,
  net_days integer NOT NULL DEFAULT 14 CHECK (net_days BETWEEN 0 AND 120),
  active boolean NOT NULL DEFAULT true,
  created_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX recurring_invoices_tenant ON recurring_invoices (tenant_id, next_on) WHERE deleted_at IS NULL;

CREATE TABLE invoice_settings (
  tenant_id uuid PRIMARY KEY REFERENCES tenants(id),
  config jsonb NOT NULL DEFAULT '{}'::jsonb,
  updated_at timestamptz NOT NULL DEFAULT now()
);
"""
    )
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
    op.execute("ALTER TABLE payments DROP COLUMN IF EXISTS received_on, DROP COLUMN IF EXISTS method, DROP COLUMN IF EXISTS kind, DROP COLUMN IF EXISTS note")
    op.execute(
        "ALTER TABLE invoices DROP COLUMN IF EXISTS number, DROP COLUMN IF EXISTS title, DROP COLUMN IF EXISTS issued_on, "
        "DROP COLUMN IF EXISTS sent_at, DROP COLUMN IF EXISTS viewed_at, DROP COLUMN IF EXISTS paid_at, DROP COLUMN IF EXISTS quote_id, "
        "DROP COLUMN IF EXISTS recurring_id, DROP COLUMN IF EXISTS owner_user_id, DROP COLUMN IF EXISTS pay_link, "
        "DROP COLUMN IF EXISTS dispute_reason, DROP COLUMN IF EXISTS reminders_on, DROP COLUMN IF EXISTS last_reminder_at, "
        "DROP COLUMN IF EXISTS reminder_count"
    )
