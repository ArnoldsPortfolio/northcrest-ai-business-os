# Outlook connection (Email dashboard)

Same shape as the Gmail connection, using Microsoft sign-in and Microsoft Graph. Works with Outlook.com and Microsoft 365 mailboxes.

## Acceptance criteria
1. Owner or platform admin connects Outlook through Microsoft's own sign-in; dispatchers view, sync and reply; technicians have no access.
2. Inbox and Sent Items from the last 30 days appear as conversations (grouped by Microsoft's conversation id), with attachment names. Re-syncing never duplicates.
3. A reply on an Outlook conversation is sent from that address as a reply to the customer's latest message, and is only saved if Microsoft accepted it. The sent copy found on the next sync does not duplicate it.
4. Tokens are sealed, never returned by any route, and cleared on disconnect. Microsoft rotates refresh tokens, so each refresh stores the new one.
5. Sign-in problems show the red banner with the reason; missing configuration shows a plain message.
6. Gmail keeps working unchanged; sync, disconnect, reply and the background refresh pick the right provider.
7. Consent wording stays a marked placeholder for counsel.

## Honest limits
- Tested against a fake Microsoft only. Real use needs `MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET` from an Entra app registration in Railway.
- Some Microsoft 365 organisations require an admin to approve the app before staff can connect.
- Disconnecting clears our copy of the tokens. Microsoft has no simple revoke call, so the person can also remove the app at their Microsoft account's app permissions page.
- Client secrets from Entra expire (up to 24 months); put the expiry date in a calendar.
- Sync runs on demand and when the overview opens; no scheduler or push yet.

## Next
IMAP/SMTP, in test mode.
