# IMAP and SMTP connection (Email dashboard)

## Acceptance criteria
1. An owner (or platform admin) connects any mailbox with its address, an app password and server names; dispatchers view, sync and reply; technicians have no access.
2. Both servers are checked before anything is saved. A wrong password gives a plain message and saves nothing.
3. The password is sealed, never returned by any route, never in error text, and cleared on disconnect.
4. Only encrypted ports are accepted; server names pointing at private or internal addresses are refused.
5. Inbox and Sent (30 days) appear as conversations, grouped by reference headers, with attachment names. Re-syncing never duplicates, and messages are not marked as read.
6. A reply goes out over SMTP in the same conversation, is only saved if the server accepted it, and its sent-folder copy is not stored twice.
7. A failed sign-in or sync shows the red banner with the reason; Gmail and Outlook are unchanged.

## Honest limits
- Tested with fake servers only; a real mailbox has not been connected.
- Some providers (for example accounts that require OAuth only) will not accept app passwords.
- No push: sync runs on demand and when the overview opens.
