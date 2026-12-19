"""approved applications become companies: the platform admin can create a company and its owner from one application

Revision ID: 0043_application_company
Revises: 0042_signup_applications
"""

from alembic import op

revision = "0043_application_company"
down_revision = "0042_signup_applications"
branch_labels = None
depends_on = None

_SIGNATURE = "uuid, jsonb, text, text[], text"


def upgrade() -> None:
    op.execute(
        f"""
ALTER TABLE signup_applications ADD COLUMN tenant_id uuid;
GRANT SELECT, UPDATE ON signup_applications TO northcrest_platform;

-- Creates the company, its owner and its module switches in one step, then links the application. The password arrives already hashed.
-- Only the platform role may run it. A second call for the same application is refused.
CREATE FUNCTION platform_create_company(
  p_application uuid, p_config jsonb, p_owner_hash text, p_modules text[], p_slug text
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  app signup_applications%ROWTYPE;
  new_slug text := p_slug;
  new_tenant uuid;
  tries int := 1;
  each_module text;
BEGIN
  SELECT * INTO app FROM signup_applications WHERE id = p_application FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'application_not_found' USING ERRCODE = 'P0001';
  END IF;
  IF app.tenant_id IS NOT NULL THEN
    RAISE EXCEPTION 'company_already_created' USING ERRCODE = 'P0001';
  END IF;
  WHILE EXISTS (SELECT 1 FROM tenants WHERE slug = new_slug) LOOP
    tries := tries + 1;
    new_slug := left(p_slug, 44) || '-' || tries;
  END LOOP;
  INSERT INTO tenants (slug, name, timezone, vertical, config, go_live)
    VALUES (new_slug, app.company_name, COALESCE(NULLIF(app.timezone, ''), 'America/Los_Angeles'), 'home_services', p_config, false)
    RETURNING id INTO new_tenant;
  PERFORM set_config('app.tenant_id', new_tenant::text, true);
  INSERT INTO users (tenant_id, email, full_name, role, password_hash)
    VALUES (new_tenant, lower(app.email), app.contact_name, 'owner', p_owner_hash);
  FOREACH each_module IN ARRAY p_modules LOOP
    INSERT INTO tenant_workflow_modules (tenant_id, module_key, enabled) VALUES (new_tenant, each_module, false)
      ON CONFLICT (tenant_id, module_key) DO NOTHING;
  END LOOP;
  UPDATE signup_applications SET tenant_id = new_tenant, status = 'approved', updated_at = now() WHERE id = p_application;
  RETURN new_tenant;
END
$$;
REVOKE ALL ON FUNCTION platform_create_company({_SIGNATURE}) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_create_company({_SIGNATURE}) TO northcrest_platform;
"""
    )


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS platform_create_company({_SIGNATURE})")
    op.execute("ALTER TABLE signup_applications DROP COLUMN IF EXISTS tenant_id")
