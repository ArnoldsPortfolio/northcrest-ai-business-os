-- Local login roles. Passwords are psql variables from init-roles.sh.
-- This file has no password literals. Local defaults live in docker-compose.yml and .env.example.
-- When set_platform_password is 0, northcrest_platform is created with no password.

CREATE ROLE northcrest_app LOGIN PASSWORD :'app_password' NOSUPERUSER NOBYPASSRLS;
-- The worker cannot bypass row-level security. Cross-tenant outbox claim goes through
-- claim_pending_outbox (migration 0006), which is SECURITY DEFINER. The worker then sets
-- app.tenant_id and updates that tenant's row under RLS.
CREATE ROLE northcrest_worker LOGIN PASSWORD :'worker_password' NOSUPERUSER NOBYPASSRLS;
-- Writes workflow-module entitlements for any tenant. The app role cannot.
\if :set_platform_password
CREATE ROLE northcrest_platform LOGIN PASSWORD :'platform_password' NOSUPERUSER NOBYPASSRLS;
\else
CREATE ROLE northcrest_platform LOGIN NOSUPERUSER NOBYPASSRLS;
\endif
GRANT ALL ON SCHEMA public TO northcrest_app;
GRANT ALL ON SCHEMA public TO northcrest_worker;
GRANT USAGE ON SCHEMA public TO northcrest_platform;
