CREATE ROLE northcrest_app LOGIN PASSWORD 'northcrest_app' NOSUPERUSER NOBYPASSRLS;
-- The worker cannot bypass row-level security. Cross-tenant outbox claim goes through
-- claim_pending_outbox (migration 0006), which is SECURITY DEFINER. The worker then sets
-- app.tenant_id and updates that tenant's row under RLS.
CREATE ROLE northcrest_worker LOGIN PASSWORD 'northcrest_worker' NOSUPERUSER NOBYPASSRLS;
-- Writes workflow-module entitlements for any tenant. The app role cannot.
CREATE ROLE northcrest_platform LOGIN PASSWORD 'northcrest_platform' NOSUPERUSER NOBYPASSRLS;
GRANT ALL ON SCHEMA public TO northcrest_app;
GRANT ALL ON SCHEMA public TO northcrest_worker;
GRANT USAGE ON SCHEMA public TO northcrest_platform;
