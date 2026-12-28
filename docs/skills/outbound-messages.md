# Outbound messages (texts and email)

Analogy: knocking on a door. You knock only if you were invited, never at night, and you stop the moment they say stop.

## Rules
1. **Consent first.** A number with no recorded "yes" is never texted. A number that said STOP is never texted until it says START. Consent is recorded with where it came from and the exact wording (`consent_records`).
2. **Every way a lead arrives records consent the same way**: form checkbox, staff checkbox, spoken yes after the disclosure. An unconfirmed call records none.
3. **Quiet hours** hold a text until they end, in the company's time zone. **STOP, START and HELP** are handled on every inbound text.
4. **Caps.** Texts and emails count against the company's pilot caps (`PilotUsage`). A capped send fails with a plain reason; it never silently drops.
5. **Wording.** Casual, short, under 320 characters. Every automatic text ends with "Reply STOP to opt out." Texts restate the real facts (the visit time) rather than ask when the answer is known.
6. **Legal and compliance sentences are placeholders** marked `[Placeholder: counsel to review this consent wording]`, and each location is listed in `docs/runbooks/pilot-readiness.md` (counsel packet). Arnold or counsel replaces them; you do not.
7. **Automatic texts are off until an owner turns them on**, and real sending needs the SignalWire number and keys in Railway.
8. **Never send a real message from a test or a demo.** The provider is a mock unless keys are set. Email replies from the dashboard go out from the mailbox owner's own address only.

## Where things live
- `packages/sales/northcrest_sales/texting.py` (rules, automations, `{next_step}`), `reminders.py` (before the visit)
- `apps/worker/northcrest_worker/texting.py` runs due texts every 60 seconds for every company
- `packages/core-domain/northcrest_core/consent.py`, `sms.py`

## Tests
Cover: consent given sends; no consent is `blocked`; STOP stops; quiet hours hold; cap reached fails plainly; a second run sends nothing more.
