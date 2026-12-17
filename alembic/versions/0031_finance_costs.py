"""finance phase 2: expenses with approval, monthly budgets, compliance dates, and a cost category on supplier invoices

Revision ID: 0031_finance_costs
Revises: 0030_invoicing
"""

from alembic import op

revision = "0031_finance_costs"
down_revision = "0030_invoicing"
branch_labels = None
depends_on = None

_TABLES = ("expenses", "budgets", "compliance_items")
_KINDS = "'customer', 'supplier', 'payment', 'expense', 'budget', 'compliance'"


def upgrade() -> None:
    op.execute(
        f"""
ALTER TABLE supplier_invoices ADD COLUMN category text NOT NULL DEFAULT 'Other';
ALTER TABLE invoice_events DROP CONSTRAINT IF EXISTS invoice_events_subject_kind_check;
ALTER TABLE invoice_events ADD CONSTRAINT invoice_events_subject_kind_check CHECK (subject_kind IN ({_KINDS}));

CREATE TABLE expenses (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  spent_on date NOT NULL DEFAULT CURRENT_DATE,
  vendor text NOT NULL,
  description text NOT NULL DEFAULT '',
  amount numeric(14, 2) NOT NULL CHECK (amount > 0),
  category text NOT NULL DEFAULT 'Other',
  status text NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted', 'approved', 'rejected')),
  source text NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'receipt')),
  receipt_text text NOT NULL DEFAULT '',
  contact_id uuid,
  invoice_id uuid,
  submitted_by uuid,
  decided_by uuid,
  decided_at timestamptz,
  reject_reason text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX expenses_tenant ON expenses (tenant_id, spent_on DESC) WHERE deleted_at IS NULL;

CREATE TABLE budgets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  category text NOT NULL,
  monthly_amount numeric(14, 2) NOT NULL CHECK (monthly_amount > 0),
  alert_at_pct integer NOT NULL DEFAULT 80 CHECK (alert_at_pct BETWEEN 50 AND 100),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, category)
);

CREATE TABLE compliance_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  title text NOT NULL,
  kind text NOT NULL DEFAULT 'other' CHECK (kind IN ('tax', 'license', 'insurance', 'other')),
  due_on date NOT NULL,
  note text NOT NULL DEFAULT '',
  done_at timestamptz,
  created_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX compliance_items_tenant ON compliance_items (tenant_id, due_on) WHERE deleted_at IS NULL;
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
    op.execute("DELETE FROM invoice_events WHERE subject_kind IN ('expense', 'budget', 'compliance')")
    op.execute("ALTER TABLE invoice_events DROP CONSTRAINT IF EXISTS invoice_events_subject_kind_check")
    op.execute("ALTER TABLE invoice_events ADD CONSTRAINT invoice_events_subject_kind_check CHECK (subject_kind IN ('customer', 'supplier', 'payment'))")
    op.execute("ALTER TABLE supplier_invoices DROP COLUMN IF EXISTS category")
