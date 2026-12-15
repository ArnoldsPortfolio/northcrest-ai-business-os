# ADR 0024: F2–F23 are tenant modules the platform admin turns on

Date: 2026-12-14
Status: **Superseded/Cancelled** on 2026-12-15. Module switches for the node canvas are out of the product plan with that canvas. The decision is [Agent personas and avatars](../requirements/agent-personas-and-avatars.md). The text below is the old decision. It is not the plan. The code it names stays until a cleanup pass.

## Context

F1 is the runnable lead graph. F2–F23 are specified by their Excalidraw diagrams and registered in the catalog, and they are not runnable graphs. A tenant still needs a way to have a module available or unavailable. The person who decides that is the North Crest platform admin, not the tenant's owner or dispatcher.

[ADR 0005](0005-tenant-from-trusted-session.md) says a tenant id comes from the session. [ADR 0010](0010-staff-sessions-and-roles.md) already separates the platform admin from tenant staff. This decision uses that split for module entitlements.

## Decision

- F2–F23 are modules in `module_registry`. Each module names one port, the first port on its catalog row, and points at its diagram. F1 is not a module. It keeps running as it does today.
- `tenant_workflow_modules` stores one row per tenant and module, with `enabled`. The table has forced row-level security. `northcrest_app` may `SELECT` rows where `tenant_id = app_tenant()`. It has no insert, update, or delete grant. `northcrest_platform` may write any tenant's row. That database role is not a staff role and is not granted from the desk.
- The session tenant is the only tenant a staff request can read. `GET /v1/workflows/modules` returns that tenant's flags. A disabled module rejects `POST /v1/workflows/modules/{key}/trigger`, and the workflow executor refuses to start a run whose graph contains that module.
- `PUT /v1/platform/workflow-modules/{tenant_id}/{module_key}` is the only write. The caller must be the platform admin. The tenant id in the path is the tenant being changed, checked only after that role check. A body tenant id is not read. Tenant staff, including the tenant owner, receive 403.
- The platform admin account is seeded as `admin@test.com` on the North Crest tenant. The password is `PLATFORM_ADMIN_PASSWORD` from the environment and is not written in the repository. The desk has no control that grants this role.
- Summit Peak's seed turns on F2, F4, F5, F12, and F19. Every other module, and every module for every other tenant, starts off.

## Options considered

- Let the tenant owner toggle modules. That puts a platform entitlement in the hands of every company.
- Store the flag on `tenants.config`. It would mix a platform decision into the tenant's own settings document, and the app role can already update parts of that document.
- Give `northcrest_app` an update grant behind a role check in Python only. A missed check, or a direct connection, would change another tenant's modules.

## Consequences

- Turning a module on does not make its graph runnable. It allows the trigger to be accepted and names the port. The diagram remains the spec.
- `0011_workflow_modules` creates `northcrest_platform` with no password unless `NORTHCREST_PLATFORM_DB_PASSWORD` is present for that migration run. The revision id stays the same, so a database already at `0011` does not run the body again. Rotate the password with `ALTER ROLE` outside of git and put the connection string in `DATABASE_URL_PLATFORM`.
- A crashed or hand-written insert from the app role fails in Postgres, not only in the API.
- The platform route is the exception to "never trust a tenant id from the client": the id is an admin target, and only the platform-admin session may send it.
