# Staging go-live smoke test

Goal: prove the core slice with real data. Sign in, import contacts, chat, form to lead, invoice with pay link, email.
Tick each box in order. If a step fails, stop and note the step number. Keys and passwords go in Railway variables only, never in chat.

## A. Prepare (Railway)

- [ ] 1. Back up the staging database (Railway Postgres backup or `pg_dump`). Note where the backup is.
- [ ] 2. Set on the API service: `COMPANY_NAME`, `OWNER_EMAIL`, `OWNER_PASSWORD`. Optional: `OWNER_FULL_NAME`, `COMPANY_TIMEZONE`.
- [ ] 3. Set `PURGE_DEMO_ON_START=1`. Redeploy once.
- [ ] 4. Deploy log shows the purge ran (or says why it refused). No error that stops the API.
- [ ] 5. Unset `PURGE_DEMO_ON_START`. Redeploy.

## B. Sign in and clean data

- [ ] 6. Sign in with `OWNER_EMAIL`. First-run setup appears. Finish it.
- [ ] 7. Home shows your company name. No Summit Peak, Red Mesa or demo people anywhere (check Customers, Sales, Dispatch).
- [ ] 8. Sign out. Sign in as a demo account (for example `jordan.hale@summitpeak.example`). It must fail.

## C. Import contacts

- [ ] 9. Open Import. Upload a small CSV of 5 to 10 real contacts. Preview shows them. Commit.
- [ ] 10. Customers lists the new contacts, nothing missing or doubled.
- [ ] 11. Upload the same file again. It is recognised as a repeat, nothing doubles.
- [ ] 12. Undo the batch. The contacts disappear. Import again so you have data for the next steps.

## D. Chat

- [ ] 13. Ask the assistant: "How many customers do I have?" The answer matches Customers.
- [ ] 14. Ask: "Add a lead for [one of your contacts], needs a quote for a fence repair." Lead appears in Sales.
- [ ] 15. Ask two jobs in one request: "Look up [contact] and add a task to call them tomorrow." Both happen, short recap at the end.
- [ ] 16. Insights, Model use panel shows the turns you just ran (tokens and calls per turn).

## E. Form to lead

- [ ] 17. Marketing, create a lead form. Open its public link in a private window and submit it.
- [ ] 18. A new lead shows in Sales with the form's details.

## F. Invoice with pay link (test mode only)

- [ ] 19. Create an invoice for a contact. Open the pay link. Page loads with the right company and amount.
- [ ] 20. Real card payments are NOT tested yet (Stripe test mode comes later). Stop at the page loading.

## G. Email (after Resend is set up)

- [ ] 21. Marketing, save your mailing address, press "Send me a test". It lands in your inbox.
- [ ] 22. Ask the assistant: "Email me hello". It lands in your inbox.
- [ ] 23. Click the unsubscribe link in a campaign test. Page confirms. The subscriber shows as unsubscribed.

## H. Safety checks

- [ ] 24. Settings, Download my data. A ZIP downloads. `contacts.csv` holds your contacts only, and no token or password columns.
- [ ] 25. Sign in as a dispatcher or technician (Settings, Team, invite one). They cannot see money, Marketing or Download my data.
- [ ] 26. Phone, SMS and card steps are skipped on purpose. They need SignalWire and Stripe accounts.

## Result

Write down the last step that passed and any step that failed. Send that to the assistant in the next session. Do not paste keys or passwords.
