CREATE ROLE northcrest_app LOGIN PASSWORD 'northcrest_app' NOSUPERUSER NOBYPASSRLS;
CREATE ROLE northcrest_worker LOGIN PASSWORD 'northcrest_worker' NOSUPERUSER BYPASSRLS;
GRANT ALL ON SCHEMA public TO northcrest_app;
GRANT ALL ON SCHEMA public TO northcrest_worker;
