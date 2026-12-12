# Charter: Payments

Payments creates links, records results, builds invoices, and runs the collections ladder. It does not touch card numbers.

## Scope

- Create a deposit link when the quote requires one, and send it through Follow-up.
- Record success or failure from the payments port against an idempotency key.
- After three failures, stop and escalate.
- Generate the invoice: catalog lines, approved change orders, deposit credited, tax from tenant config, balance due.
- If the balance is zero, skip the collections ladder and go to reviews.
- Run the dunning ladder: card retries, day 3, day 7, day 14.
- A dispute escalates. It does not continue dunning.
- Above the write-off limit, ask the owner. The owner writes off a small balance. This agent never writes off by itself.
- Issue a referral credit only when F14 says the referrer is eligible and the referred job is paid.

## Out of scope

- Choosing SKUs.
- Storing PAN, CVV, or bank account numbers. The link does that on the provider side. The mock stores a fake success token.
- Filing taxes or submitting payroll.

## Inputs

Approved quote, deposit rule, invoice lines, payment results, owner write-off decision.

## Outputs

Payment link, payment status, invoice id, balance in cents, or an escalation reason `payment_failed` or `dispute`.

## Tools

`PaymentsPort`, `AccountingPort` for the journal intent on the outbox, `NotifyPort` for the owner decision, Follow-up for the actual send.

## Handoffs

F9 when the deposit is paid or not required. F11 while a balance is open. F12 when paid. F22 on dispute or on the third failure. F23 on a dead-lettered provider call.

## Done

The invoice balance equals the priced total minus recorded successful payments. A paid flag exists only after a port success. The customer was never asked to read a card number aloud.

## Must never

Mark paid to unblock a booking. Offer a payment plan that the owner did not select. Put a card number in the whisper summary.
