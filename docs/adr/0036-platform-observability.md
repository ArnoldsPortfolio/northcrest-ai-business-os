# ADR 0036: Platform observability dashboard

Date: 2026-12-21
Status: Accepted for this change

The platform admin needs one place to see deploy health, signup and usage totals, SMS and reminder counts, and recent errors. Company staff do not. The desk page is `/observability` and the API is `GET /v1/admin/observability`, guarded the same way as `/quotas`.

Structured events live in `observability_events` with forced row-level security. The app and worker insert. Only the platform role reads. Log lines are redacted. Retention defaults to 21 days and cannot be set outside 14 to 30.

Railway deploy status is optional. A missing `RAILWAY_API_TOKEN` returns `not_configured` and does not fail the request.
