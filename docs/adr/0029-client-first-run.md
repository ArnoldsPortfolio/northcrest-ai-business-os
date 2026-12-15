# ADR 0029: A new company owner gets a plain first-run, then one draft on the canvas

Date: 2026-12-14
Status: The canvas ending is **Superseded/Cancelled** on 2026-12-15. Opening a draft on the node canvas is out of the product plan. See [Agent personas and avatars](../requirements/agent-personas-and-avatars.md). The sign-in page and the setup questions in the text below are not the canvas. The code stays until a cleanup pass.

## Context

The desk sign-in and the onboarding page read like a tool for the people building North Crest. A home-services owner, such as someone running a landscaping company, should see their company name, confirm a few basics, pick the first job they want handled, and land on that job on the existing canvas.

F18 in the catalog is still the platform checklist for creating a company and an owner login. This decision starts after that person can sign in. It does not create companies, change passwords, or change the session cookie.

[ADR 0005](0005-tenant-from-trusted-session.md) says the tenant id comes from the session. [ADR 0023](0023-langgraph-workflow-nodes.md) says F1 is the runnable graph and F2–F23 are catalog entries.

## Decision

- Sign-in stays the same request: `POST /v1/session/login`, then the desk. The page shows North Crest, the email, the password, and a plain sentence when the attempt fails. It does not show addresses, environment names, or ids.
- `client_onboarding` has one row per company, forced row-level security, and `tenant_id = app_tenant()` on every read and write. The API ignores a tenant id in the body.
- No row means the owner still needs setup. `needed` means they started. `completed` and `skipped` mean the welcome stays off. Migration 0017 marks companies that already exist as skipped. The local seed does the same for Summit Peak, Red Mesa, and North Crest. A company created after that, with no row, sees the welcome.
- Only the owner role can save, skip, reopen, or finish. A dispatcher or technician is not redirected into setup.
- The jobs the owner sees are plain sentences. Each one points at a catalog graph. The lead job is F1 and is placed on the draft. Booking, billing, and reviews are F5, F10, and F12. Those graphs are not runnable, so the draft has no node and the canvas opens that catalog diagram.
- Finish calls the existing `create_workflow`. A second finish returns the same draft. Skip does not create one.

## Options considered

- Keep the checklist that named row-level security and a mock number. That is the platform checklist, not a client's first minute.
- Store the flag only in the browser. A new device would show the welcome again, and the server would not know the company had finished.
- Let the owner place F5, F10, or F12 as runnable nodes. The graph validator rejects those keys today.

## Consequences

- Existing demo companies do not see the welcome after this migration. A brand-new company does, until the owner finishes or skips.
- The canvas still uses the catalog diagram labels. The setup screens do not.
- F18 is unchanged. Creating the company and the owner login is still a separate step.
