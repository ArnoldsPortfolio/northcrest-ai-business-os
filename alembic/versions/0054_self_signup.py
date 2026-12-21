"""Instant self-signup: a public caller can create a company and its owner in one step

Revision ID: 0054_self_signup
Revises: 0053_product_feedback
"""

from alembic import op

revision = "0054_self_signup"
down_revision = "0053_product_feedback"
branch_labels = None
depends_on = None

_SIGNATURE = "text, text, text, text, jsonb, text[], text"


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS app_self_signup({_SIGNATURE})")


_UPGRADE = f"""
-- Creates a company, its owner, and its module switches. The password arrives already hashed.
-- The app role may run it. A live email that is already on file is refused.
CREATE FUNCTION app_self_signup(
  p_email text, p_password_hash text, p_full_name text, p_company_name text,
  p_config jsonb, p_modules text[], p_slug text
) RETURNS TABLE (user_id uuid, tenant_id uuid, role text, full_name text, session_version integer)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  new_slug text := p_slug;
  new_tenant uuid;
  new_user uuid;
  tries int := 1;
  each_module text;
  clean_email text := lower(trim(p_email));
BEGIN
  PERFORM pg_advisory_xact_lock(hashtext(clean_email));
  IF EXISTS (SELECT 1 FROM users WHERE lower(email) = clean_email AND deleted_at IS NULL) THEN
    RAISE EXCEPTION 'email_taken' USING ERRCODE = 'P0001';
  END IF;
  WHILE EXISTS (SELECT 1 FROM tenants WHERE slug = new_slug) LOOP
    tries := tries + 1;
    new_slug := left(p_slug, 44) || '-' || tries;
  END LOOP;
  INSERT INTO tenants (slug, name, timezone, vertical, config, go_live)
    VALUES (new_slug, p_company_name, 'America/Los_Angeles', 'home_services', p_config, false)
    RETURNING id INTO new_tenant;
  PERFORM set_config('app.tenant_id', new_tenant::text, true);
  INSERT INTO users (tenant_id, email, full_name, role, password_hash)
    VALUES (new_tenant, clean_email, p_full_name, 'owner', p_password_hash)
    RETURNING id INTO new_user;
  FOREACH each_module IN ARRAY p_modules LOOP
    INSERT INTO tenant_workflow_modules (tenant_id, module_key, enabled) VALUES (new_tenant, each_module, false)
      ON CONFLICT (tenant_id, module_key) DO NOTHING;
  END LOOP;
  user_id := new_user;
  tenant_id := new_tenant;
  role := 'owner';
  full_name := p_full_name;
  session_version := 1;
  RETURN NEXT;
END
$$;
REVOKE ALL ON FUNCTION app_self_signup({_SIGNATURE}) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_self_signup({_SIGNATURE}) TO northcrest_app;
"""
