# ADR 0010: Staff sessions, four roles, callers are not users

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

Owners, dispatchers, technicians, and North Crest platform admins share one UI and must not share one set of powers. Callers and customers reach the system by phone, SMS, and web forms. They do not get a staff login in v1. Authentication bolted on after the flows exist is a common source of leaks.

## Decision

- Staff sign in with email and a password. The password is hashed (scrypt or argon2). The session is an httpOnly, Secure, SameSite cookie. The cookie token carries the user id, the tenant id, and the role. The tenant id in the token is the one from the user row at login (ADR 0005).
- Roles:
  - **Owner** — settings, price book, quote approval, write-offs, digest, user invites for their tenant.
  - **Dispatcher** — inbox, pipeline, dispatch board, escalations, simulated calls and texts.
  - **Technician** — their assigned jobs, checklist, photos, and time. They do not approve quotes or change tenant settings.
  - **Platform admin** — North Crest staff. Create a tenant, run the isolation check, see adapter health for the tenant they just opened. They do not get a blanket view of every tenant's customers.
- The API authorizes every route from the session role. Hiding a button is not the control.
- The Personal Assistant Agent follows the same roles. The owner will decide suggestions and memory. A dispatcher may chat and read. A technician and a platform admin get no access. See [ADR 0015](0015-personal-assistant-agent.md).
- Webhooks use HMAC signatures and a timestamp window, not staff cookies.
- Customer identity before a booking change is a separate check (two facts), specified on F3. That is not a staff session.
- v1 does not add SSO. The port for identity can grow later without changing the role names.

## Options considered

- A shared password per company. Cheaper, and there is no way to tell which person approved a quote.
- Full enterprise SSO now. Right for later, and it is not required to prove the journey.

## Consequences

- Seed users in local development are fictional and documented as local-only.
- Approval rows store the staff user id.
- A technician route that reads invoices or another technician's customers fails the authorization test.
- Platform-admin actions write an audit row that contains ids, not contact details.
