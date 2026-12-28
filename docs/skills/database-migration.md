# Database migration

Analogy: changing the foundation of a house with people living in it. Small, reversible, and every room keeps its lock.

## Steps
1. **Next number.** Look at the highest file in `alembic/versions/`. Name yours `00NN_short_name.py` with `down_revision` set to the current head.
2. **Update the head in the same change**: the assertion in `tests/test_agent_chat_history.py` and the "Migration head" line in `AGENTS.md`. The test fails if you forget.
3. **New table checklist** (copy `0045_mail_dashboard.py`):
   - `tenant_id uuid NOT NULL REFERENCES tenants(id)`
   - `ENABLE` and `FORCE ROW LEVEL SECURITY`, policy `tenant_isolation USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())`
   - `GRANT` to `northcrest_app`, and to `northcrest_worker` if the worker touches it
   - Check constraints on text length and allowed values
   - `deleted_at` for soft delete where people can remove rows
4. **A public route needs a company lookup.** Add a narrow `SECURITY DEFINER` function that takes a hash and returns ids only (see `app_resolve_mail_key`, `app_resolve_lead_key`). `REVOKE ALL ... FROM PUBLIC`, then `GRANT EXECUTE` to the role that calls it. Never give a public route a table grant.
5. **Write a downgrade** that really undoes it.
6. **Changing existing data**: change only rows nobody edited (match the old text exactly) so a company's own wording is never overwritten (see `0074`).
7. **A new constraint on existing rows**: widen first, backfill, then tighten.

## Test it
- Build a fresh database and run `python -m northcrest_db.migrate`. It must apply cleanly from nothing.
- Add a test for the wall: a second company must not see the first company's rows.

## Never
- Edit an old migration that has been merged. Add a new one.
- Put a secret, a real phone number or a real email in a migration.
