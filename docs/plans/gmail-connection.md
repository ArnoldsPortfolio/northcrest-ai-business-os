# Gmail connection (Email dashboard)

## Goal
Let an owner connect a real Gmail inbox so the Email screen shows real conversations and replies go out from that address.

## Acceptance criteria
1. Owner or platform admin can connect Gmail through Google's own sign-in; dispatchers can view and reply but not connect or disconnect; technicians have no access.
2. Recent conversations (30 days) appear after connecting, once, with attachment names, and re-syncing never duplicates.
3. A reply on a Gmail conversation is sent from that address in the same conversation, and is only saved in the inbox if Google accepted it.
4. Tokens are sealed, never returned by any route, and cleared on disconnect (Google is also asked to revoke).
5. Any sign-in problem shows a plain banner with the reason and a way to reconnect.
6. If Google or CONNECTOR_SECRET is not configured, the screen says so; nothing crashes.
7. Consent wording is a marked placeholder for counsel.

## Honest limits
- Verified against a fake Google only. A real connection needs `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in Railway.
- `gmail.readonly` is a restricted scope: beyond Testing mode (100 test users, 7-day sign-ins) it needs Google verification and a paid yearly security assessment.
- Sync runs on demand and when the overview opens; there is no scheduler or push yet.

## Next
Outlook, then IMAP/SMTP, one at a time in test mode.
