# ADR 0005: Tenant id comes from a trusted fact, never from the payload

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

A multi-tenant API that trusts `tenant_id` from a JSON body, a hidden form field, or a model tool argument will leak data the first time a caller picks a different id. The model is not a trusted party. The webhook body is not a trusted party.

## Decision

The tenant id is set only by the tenancy package, from one of these trusted facts:

- A staff session cookie, looked up to the user row, which already stores that user's tenant.
- The dialed phone number, looked up in `phone_numbers`.
- A form key or webhook key id, looked up in `channel_keys`, after the signature and timestamp check out.

If none of those match, the request stops. The agent does not guess a tenant.

The resolved id is written onto the graph state by the supervisor at the start of the turn. Later nodes may read it. They may not replace it with a value from the customer, the model, or the body. Database statements read the session setting, as ADR 0002 describes.

## Options considered

- Accept a tenant id from the client and check membership. One missed check, or one model tool that forwards the argument, crosses tenants.
- Infer the tenant from the message text ("this is Summit Peak"). That is a guess, and the spec forbids it.

## Consequences

- Simulator buttons in the UI run as the signed-in staff member's tenant.
- Tests include a body that names another tenant and prove the write still lands on the session tenant, or is rejected.
- Channel secrets are hashed at rest. The signing secret verifies the payload. It is not itself the tenant id printed in logs.
