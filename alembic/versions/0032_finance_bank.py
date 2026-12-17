"""finance phase 3: bank statement lines with explainable matches, and early-pay discount terms on supplier invoices

Revision ID: 0032_finance_bank
Revises: 0031_finance_costs
"""

from alembic import op

revision = "0032_finance_bank"
down_revision = "0031_finance_costs"
branch_labels = None
depends_on = None

_KINDS = "'customer', 'supplier', 'payment', 'expense', 'budget', 'compliance', 'bank'"
_OLD = "'customer', 'supplier', 'payment', 'expense', 'budget', 'compliance'"


def upgrade() -> None:
    op.execute(
        f"""
ALTER TABLE supplier_invoices ADD COLUMN discount_pct numeric(5, 2) NOT NULL DEFAULT 0 CHECK (discount_pct >= 0 AND discount_pct <= 50);
ALTER TABLE supplier_invoices ADD COLUMN discount_days integer NOT NULL DEFAULT 0 CHECK (discount_days >= 0 AND discount_days <= 120);
ALTER TABLE invoice_events DROP CONSTRAINT IF EXISTS invoice_events_subject_kind_check;
ALTER TABLE invoice_events ADD CONSTRAINT invoice_events_subject_kind_check CHECK (subject_kind IN ({_KINDS}));

CREATE TABLE bank_lines (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  posted_on date NOT NULL,
  description text NOT NULL DEFAULT '',
  amount numeric(14, 2) NOT NULL CHECK (amount <> 0),
  status text NOT NULL DEFAULT 'unmatched' CHECK (status IN ('unmatched', 'matched', 'ignored')),
  match_kind text CHECK (match_kind IN ('invoice', 'bill', 'expense')),
  match_id uuid,
  match_reason text NOT NULL DEFAULT '',
  matched_by uuid,
  matched_at timestamptz,
  imported_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX bank_lines_tenant ON bank_lines (tenant_id, posted_on DESC) WHERE deleted_at IS NULL;
ALTER TABLE bank_lines ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON bank_lines;
CREATE POLICY tenant_isolation ON bank_lines USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON bank_lines TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON bank_lines TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS bank_lines CASCADE")
    op.execute("DELETE FROM invoice_events WHERE subject_kind = 'bank'")
    op.execute("ALTER TABLE invoice_events DROP CONSTRAINT IF EXISTS invoice_events_subject_kind_check")
    op.execute(f"ALTER TABLE invoice_events ADD CONSTRAINT invoice_events_subject_kind_check CHECK (subject_kind IN ({_OLD}))")
    op.execute("ALTER TABLE supplier_invoices DROP COLUMN IF EXISTS discount_days, DROP COLUMN IF EXISTS discount_pct")
