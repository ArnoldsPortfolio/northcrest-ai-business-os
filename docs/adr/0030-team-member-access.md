# ADR 0030: Team access with fixed roles on the user row

Date: 2026-12-15
Status: Accepted

## Context

Owners need to invite office staff and technicians into the company they already run. The desk already signs a person in with an email and a password. [ADR 0010](0010-staff-sessions-and-roles.md) stores the role on the user row and copies it into the session cookie. [ADR 0005](0005-tenant-from-trusted-session.md) takes the company id from that user row. Replacing that login would fork every route that already calls `current_user`.

The people who use this desk are home-services owners. They need Owner, Admin, and Technician. They do not need a custom permission builder.

## Decision

- The role stays on `users.role`. A person still belongs to one company. The session cookie still proves who they are. Each request re-reads that user row, so a role change or a removal applies before the cookie expires. The company id on the new request is the one on the user row, never a value from the body.
- Inviting someone adds a `staff_invites` row in the signed-in company. The raw token is mailed once. The database stores only its hash. The link expires in seven days, works once, and can be revoked. Accepting it creates a user in that same company with the password hasher the login already uses, then issues the same session cookie.
- The invitation is written to the existing outbox with topic `staff.invite`. Creating the invite also returns `accept_url` to the owner, and sends the same link over SMTP when email is configured. Staging can finish an invite from that link even when no worker is running.
- Roles an owner can assign are fixed: Owner, Admin, and Technician. Dispatcher and platform admin stay as they are so existing accounts keep working. Admin can manage leads and the schedule, and can read workflow run state. Admin cannot edit workflows, open money records, invite, remove, or change roles. Technician can see assigned jobs and update job status. Technician cannot manage leads, the schedule, workflows, money, or the team.
- `StaffPolicy` is the only allow-list for these actions. An unknown role is denied. Hiding a button is not the control. Workflow, dispatch, and assistant checks call this policy.
- The last owner cannot be demoted or removed. The service checks, and a database trigger rejects the update if the service is bypassed.
- New tables use the same row-level security as the rest of the schema: `tenant_id = app_tenant()`. Claiming an invitation uses a security-definer function, the same pattern as `app_authenticate`, because the person has no session yet. The function takes the token hash, not a company id.

## Options considered

- A membership table that holds the role, with the user row only storing the password. That fits a person who works at two companies. This product does not. Login, the cookie, and every existing role check already read `users.role`. A second table would be a second source of truth.
- Custom permissions per person. Flexible, and it is the wrong screen for an owner who needs three plain choices.
- A passwordless magic link. The invite link is already a one-time URL. Signing them in without a password would be a second login. The existing session is a password session, so they set a password and then use that login.

## Consequences

- Existing companies keep their owners, dispatchers, and technicians. The migration only widens the role check and adds the invite table.
- A removed person keeps a signed cookie until the next request, which then fails because the user row is gone.
- Dispatcher can still open money records and edit workflows. That preserves the desk they already have. Admin, the new office role, cannot.
- Assistant threads stay with the person who wrote them, inside the company. A new member does not receive someone else's chat.
- Customer consent is unchanged. An invitation is mail to a staff address through the outbox. It does not grant SMS or email consent for a contact.
