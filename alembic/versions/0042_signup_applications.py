"""sign-up applications: a public intake form saves what we need to set up a new client, for the platform admin to review

Revision ID: 0042_signup_applications
Revises: 0041_model_usage
"""

from alembic import op

revision = "0042_signup_applications"
down_revision = "0041_model_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE signup_applications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  company_name text NOT NULL,
  contact_name text NOT NULL,
  email text NOT NULL,
  phone text NOT NULL DEFAULT '',
  industry text NOT NULL DEFAULT '',
  team_size text NOT NULL DEFAULT '',
  timezone text NOT NULL DEFAULT '',
  current_tools text NOT NULL DEFAULT '',
  wants text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'contacted', 'approved', 'declined')),
  notes text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX signup_applications_recent ON signup_applications (created_at DESC);
CREATE INDEX signup_applications_email ON signup_applications (lower(email), created_at DESC);
ALTER TABLE signup_applications ENABLE ROW LEVEL SECURITY;
-- Nobody but the platform admin role can read or change applications. The public form goes through the function below.
CREATE POLICY platform_all ON signup_applications FOR ALL TO northcrest_platform USING (true) WITH CHECK (true);
GRANT SELECT, UPDATE ON signup_applications TO northcrest_platform;

-- A visitor has no session. This function only inserts one row, repeats of the same email within a day return the first row,
-- and more than 60 new applications in an hour are refused.
CREATE FUNCTION app_submit_application(
  p_company text, p_contact text, p_email text, p_phone text, p_industry text,
  p_team_size text, p_timezone text, p_tools text, p_wants text
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  found uuid;
BEGIN
  SELECT id INTO found FROM signup_applications
    WHERE lower(email) = lower(p_email) AND created_at > now() - interval '1 day' ORDER BY created_at LIMIT 1;
  IF found IS NOT NULL THEN
    RETURN found;
  END IF;
  IF (SELECT count(*) FROM signup_applications WHERE created_at > now() - interval '1 hour') >= 60 THEN
    RAISE EXCEPTION 'too_many_applications' USING ERRCODE = 'P0001';
  END IF;
  INSERT INTO signup_applications (company_name, contact_name, email, phone, industry, team_size, timezone, current_tools, wants)
    VALUES (p_company, p_contact, p_email, p_phone, p_industry, p_team_size, p_timezone, p_tools, p_wants)
    RETURNING id INTO found;
  RETURN found;
END
$$;
REVOKE ALL ON FUNCTION app_submit_application(text, text, text, text, text, text, text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_submit_application(text, text, text, text, text, text, text, text, text) TO northcrest_app;
"""
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_submit_application(text, text, text, text, text, text, text, text, text)")
    op.execute("DROP TABLE IF EXISTS signup_applications")
