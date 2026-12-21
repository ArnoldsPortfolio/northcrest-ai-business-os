# ADR 0032: Instant self-signup creates a company and signs the owner in

Date: 2026-12-21
Status: Accepted

## Context

A new company used to fill `/get-started` and wait for the platform admin to create the owner login. That blocked the core slice: sign in, then work. The tenant still comes only from the session ([ADR 0005](0005-tenant-from-trusted-session.md)). Company creation already has a platform-only function. The app role must not insert tenants directly.

## Decision

- `POST /v1/auth/signup` (desk `/signup`) takes email, password, full name, and company name. It uses the same password rules as reset and invite accept.
- One `SECURITY DEFINER` function, `app_self_signup` (migration 0054), creates the company, the owner, and the module switches. The app role may execute it. The function refuses a live email that is already on file.
- A successful signup sets the same HttpOnly session cookie as login and returns the owner into the new workspace. Later requests still read the company from the session.
- Signup is rate limited with the existing proxy-safe limiter, counting every attempt per IP plus email and per IP.
- `/get-started` stays available as the reviewed intake form, with a clear link to create an account now. Platform-admin company creation from an application is unchanged.
- Login, logout, password reset, invite accept, and row-level security stay as they are.

## Options considered

- Keep admin review as the only path. Safer against junk companies, and it blocks a person who wants to start today.
- Let the app role insert tenants. That would weaken the grant that keeps company creation on a trusted function.
- Hide whether an email is taken. Signup cannot finish without saying the address is in use, so the 409 is plain and does not include account details.

## Consequences

- Open signup can create empty companies. Rate limits, password hashing, and per-company pilot caps slow that down. The platform admin can override one company's caps without a redeploy. Billing and email verification can come later.
- The same email still cannot sign up twice. An invite into a second company remains a separate team path.
