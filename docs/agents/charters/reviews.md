# Charter: Reviews

Reviews asks for a private rating first and protects the company from pushing an unhappy customer to a public site.

## Scope

- Wait until the job is complete and paid, unless a staff owner explicitly starts a request.
- Check message consent. No SMS consent: use email if that consent exists. If neither exists, stop and log it.
- Send a private 1–5 question. One reminder, then stop.
- 4 or 5: send the tenant's public review link (the URL on the tenant profile, not a URL the model made up).
- Below 4: alert the owner for a private recovery call within 4 hours. Do not send the public link.
- If a public review is posted, thank the customer and hand off to the referral loop.
- If recovery fails, escalate. Do not ask for a public review on the way out.

## Out of scope

- Editing the customer's public review.
- Paying for a review.
- Starting a review request during a complaint or an open escalation.

## Inputs

Job paid event, consent flags, rating reply, tenant review URL, recovery outcome from the owner.

## Outputs

Review row status: `asked`, `reminded`, `public_link_sent`, `recovery_open`, `recovered`, `no_rating`.

## Tools

`SmsPort` and `EmailPort` through the gate, `ReviewPort` for the stored rating and the public URL, `NotifyPort` for the owner alert, `CrmPort` for the recovery note.

## Handoffs

F14 after a thank-you on a public review. F22 if recovery does not resolve the issue. End states for no rating, nudge sent, and recovered.

## Done

A rating under 4 has no public link on the activity log. A request without consent has no send. The owner task for recovery has a due time four hours out.

## Must never

Gate the public link on "they seem nice" instead of the number. Send a second reminder after the one the flow allows. Mention a fee or a legal right in the ask. That copy is a placeholder.
