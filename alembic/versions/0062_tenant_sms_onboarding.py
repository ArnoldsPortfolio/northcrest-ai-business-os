"""Self-serve texting number onboarding and carrier registration per company.

Revision ID: 0062_tenant_sms_onboarding
Revises: 0061_observability_logs
"""

from alembic import op

revision = "0062_tenant_sms_onboarding"
down_revision = "0061_observability_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_sms_slug_taken(text)")
    op.execute("DROP FUNCTION IF EXISTS app_resolve_sms_policy(text)")
    op.execute("DROP TABLE IF EXISTS tenant_sms_onboarding")


_UPGRADE = """
CREATE TABLE tenant_sms_onboarding (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL UNIQUE REFERENCES tenants(id),
  number_type text CHECK (number_type IS NULL OR number_type IN ('local', 'toll_free')),
  preferred_area_code text CHECK (preferred_area_code IS NULL OR preferred_area_code ~ '^[0-9]{3}$'),
  provisioned_phone_number text NOT NULL DEFAULT '',
  signalwire_number_sid text NOT NULL DEFAULT '',
  legal_business_name text NOT NULL DEFAULT '',
  ein_last4 text NOT NULL DEFAULT '',
  ein_sealed text NOT NULL DEFAULT '',
  business_address text NOT NULL DEFAULT '',
  website_url text NOT NULL DEFAULT '',
  contact_name text NOT NULL DEFAULT '',
  contact_email text NOT NULL DEFAULT '',
  contact_phone text NOT NULL DEFAULT '',
  opt_in_slug text,
  registration_status text NOT NULL DEFAULT 'not_started'
    CHECK (registration_status IN (
      'not_started', 'draft', 'number_provisioned', 'submitted', 'in_review', 'approved', 'rejected'
    )),
  provider_brand_id text NOT NULL DEFAULT '',
  provider_campaign_id text NOT NULL DEFAULT '',
  rejection_reason text NOT NULL DEFAULT '',
  webhook_sms_url text NOT NULL DEFAULT '',
  webhook_voice_url text NOT NULL DEFAULT '',
  webhook_status_url text NOT NULL DEFAULT '',
  submitted_at timestamptz,
  reviewed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX tenant_sms_onboarding_slug
  ON tenant_sms_onboarding (opt_in_slug)
  WHERE opt_in_slug IS NOT NULL AND deleted_at IS NULL;
CREATE TRIGGER tenant_sms_onboarding_updated BEFORE UPDATE ON tenant_sms_onboarding
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE tenant_sms_onboarding ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_sms_onboarding FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenant_sms_onboarding
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
CREATE POLICY platform_all ON tenant_sms_onboarding
  FOR ALL TO northcrest_platform
  USING (true) WITH CHECK (true);
GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_sms_onboarding TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_sms_onboarding TO northcrest_worker;
GRANT SELECT, UPDATE ON tenant_sms_onboarding TO northcrest_platform;

CREATE OR REPLACE FUNCTION app_resolve_sms_policy(p_slug text)
RETURNS TABLE (
  tenant_id uuid,
  legal_business_name text,
  business_address text,
  website_url text,
  contact_name text,
  contact_email text,
  contact_phone text,
  provisioned_phone_number text
)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id, legal_business_name, business_address, website_url, contact_name, contact_email,
         contact_phone, provisioned_phone_number
  FROM tenant_sms_onboarding
  WHERE p_slug <> '' AND opt_in_slug = p_slug AND deleted_at IS NULL
    AND legal_business_name <> ''
$$;
REVOKE ALL ON FUNCTION app_resolve_sms_policy(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_resolve_sms_policy(text) TO northcrest_app;

CREATE OR REPLACE FUNCTION app_sms_slug_taken(p_slug text)
RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT EXISTS (
    SELECT 1 FROM tenant_sms_onboarding
    WHERE p_slug <> '' AND opt_in_slug = p_slug AND deleted_at IS NULL
  )
$$;
REVOKE ALL ON FUNCTION app_sms_slug_taken(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_sms_slug_taken(text) TO northcrest_app;
"""
