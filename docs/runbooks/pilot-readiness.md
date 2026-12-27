# Pilot readiness (3 to 5 friendly companies)

Definition of done: a small private pilot with 3 to 5 friendly companies, after items 1 to 5 below. A public launch comes after the pilot.
Analogy: this page is the pre-flight checklist. Each line says who does it, what "done" looks like, and where the proof goes.
Keys and passwords go in Railway variables only, never in chat or in this file.

Status key: DONE (built and tested in the repo), YOURS (needs your accounts, keys or a person outside the repo), OPEN.

| # | Item | Status | Who | Proof it is done |
|---|------|--------|-----|------------------|
| 1 | Staging checklist with real keys | YOURS | Arnold | `staging-smoke-test.md` all ticked; result sent to the assistant |
| 2 | One real company end to end | YOURS | Arnold | Section "Pilot walk-through" below, every box ticked |
| 3 | Counsel review of the placeholders | YOURS | Counsel | Packet below returned with final wording |
| 4 | Google and Meta app review | YOURS | Arnold | Packet below; both apps show Approved or In production |
| 5 | Backups, monitoring, incident plan | DONE in repo, YOURS to switch on | Arnold | `restore_drill.sh` PASS on staging; alerts on; status page live |
| 6 | Independent security pass | YOURS | Outside tester | Report and fixes (not needed for the free pilot, needed before paying customers) |

## Items the app now does itself

- Get-started checklist on the Command Center (owner only): customers, email, website form, phone receptionist, first invoice. One next step at a time. Disappears when finished.
- Finance shows five tabs. The rest are under "More".
- Soon agents link to the Personal Assistant instead of being dead ends.
- Phone and tablet screens checked for sideways scrolling and small touch targets. Fixed what was found.

## 1. Staging checklist

Follow `docs/runbooks/staging-smoke-test.md`. Then add the live-key checks it skips on purpose:

- [ ] Gmail: add yourself as a test user first (item 4), connect, see mail, send one reply.
- [ ] Outlook: connect, see mail, send one reply.
- [ ] IMAP: connect a real mailbox, see mail.
- [ ] Meta ads: connect, press refresh, see charts.
- [ ] ElevenLabs: call the number, hear the ElevenLabs voice (not the fallback voice).
- [ ] SignalWire: send and receive one text; place one call.
- [ ] Stripe: test-mode card on the pay link, invoice flips to paid. Live mode only after the pilot companies agree.

## 2. Pilot walk-through (one real company)

- [ ] Sign up and finish first-run setup in under 5 minutes.
- [ ] Get-started checklist starts at 0 (five steps, four if the plan has no Marketing or Finance). Do each next step in order. It reaches all done and disappears.
- [ ] Import customers from a real file. Re-import does not double them.
- [ ] Connect email. A real customer email shows next to the right customer.
- [ ] Call the receptionist number. Give a problem, name and address. A lead appears in Sales with source "Phone call".
- [ ] Send an invoice with a pay link. Pay it in test mode. It shows paid.
- [ ] Open the app on a phone and a tablet. Nothing scrolls sideways. Everything reachable with one thumb.

## 3. Counsel packet

Send counsel this list. Each is wording the app shows or says. Counsel replaces the placeholder, then the "[Placeholder ...]" tag is removed in the same change.

| Wording | Where it lives |
|---------|----------------|
| Call recording and AI disclosure (NV and CA) | `packages/sales/northcrest_sales/receptionist/session.py` (disclosure line); `docs/agents/charters/voice-receptionist.md` |
| Text message consent, STOP and HELP replies, carrier wording | `packages/core-domain/northcrest_core/sms_onboarding.py`; `apps/admin-web/features/intake/TextingPanel.tsx` |
| Recording, quiet hours and deletion copy | `apps/admin-web/app/(desk)/settings/page.tsx` |
| Text consent for new leads: the web-form checkbox, the phone script's "we will also text this number a confirmation", and the staff checkbox record | `packages/sales/northcrest_sales/marketing.py` (`FORM_TEXT_CONSENT`); `packages/sales/northcrest_sales/voice.py` (`CALL_CONSENT`); `packages/sales/northcrest_sales/lead_entry.py` (`CONSENT_TEXT`) |
| Email connect consent (Gmail, Outlook, IMAP) | `apps/admin-web/features/mail/MailConnectPanel.tsx` |
| Meta ads consent | `apps/admin-web/features/marketing/MetaAdsPanel.tsx` |
| Marketing email footer and unsubscribe | marketing email builder in `packages/` (search "unsubscribe") |
| Fees shown to customers, terms of service, privacy policy | not written yet; counsel drafts, then add pages under `apps/admin-web/app/` |

Also ask counsel: does the pilot need signed pilot agreements with each company, and what do we say about call recording when the caller is in another state.

## 4. Google and Meta review packet

**Google (Gmail).** Scopes the app asks for: `gmail.readonly` (read recent threads to show them next to customers) and `gmail.send` (send replies the owner writes). Both are restricted scopes, so Google asks for a security assessment before production. Until then the OAuth consent screen stays in Testing mode and only listed test users can connect: add each pilot owner as a test user in Google Cloud Console. Needed for review: a public privacy policy URL, a short screen recording of the connect and reply flow, and the reason each scope is needed (above).

**Meta (ads).** Permission asked: `ads_read` only (read ad results, never change ads). Needed: Facebook Login redirect URI `<PUBLIC_BASE_URL>/v1/ads/meta/callback`, pilot owners added as app roles while the app is in Development mode, business verification, a privacy policy URL, and a screen recording of the connect and results flow.

## 5. Backups, monitoring, incident plan

**Backups.** Turn on Railway Postgres backups for staging and production. Run the restore drill once a week during the pilot:

```bash
DATABASE_URL_MIGRATE=<admin connection string> sh scripts/restore_drill.sh
```

PASS means a copy of the database restored and every table has the same row count. Last local run: PASS, 143 tables.

**Monitoring.** Set `APPLICATION_ALERT_EMAIL` so errors email you. Point an uptime check (for example UptimeRobot, free) at `<PUBLIC_BASE_URL>/health` every minute with an email and SMS alert to you.

**Status page.** Use a free hosted status page (for example Instatus or Better Stack) linked to that uptime check. Put its address in the footer of the sign-in page and in the pilot welcome email.

**Incident plan.**

1. Detect: uptime alert, error email, or a pilot company tells you.
2. Triage in 10 minutes: is data wrong or lost (severe), or is something just down (serious)?
3. Stop the bleeding: if a bad deploy, redeploy the previous Railway release. If a leaked key, rotate it in the provider and in Railway the same hour.
4. Tell the pilot companies within 1 hour: what broke, what they should do, next update time. Use the status page.
5. Fix, then restore data from the latest good backup only if data was lost or damaged. Run the restore drill first against a scratch database.
6. Write down what happened and one change that stops it happening again.

## 6. Security pass

Before paying customers, hire an independent tester. Scope: sign-in and sessions, company-to-company data isolation (the most important), file download and import, the public pay link, form, webhook and OAuth callback addresses, and the assistant (prompt injection). Give them a staging company with fictional data.
