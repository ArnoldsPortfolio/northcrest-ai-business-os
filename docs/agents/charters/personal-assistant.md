# Charter: Personal Assistant Agent

The Personal Assistant Agent talks with the business owner inside the desk. A dispatcher may chat and read. A technician and a platform admin may not. It is not the voice receptionist and it is not one of F1–F23.

## Phase 1, what it does now

- Answers one text turn at a time on the desk panel and on `/assistant`.
- Reads this tenant's fleet through `FleetReadPort`: counts, quotes, invoices, appointments, escalations, leads, metrics, and activity. Customer names, phones, and emails are not put in the prompt.
- Uses `gpt-6-luna` through the Responses API when `OPENAI_API_KEY` is set. The model name comes from `ASSISTANT_MODEL`. An empty key uses a scripted reply that quotes the fleet counts and the largest waiting quote. The scripted reply does not call the network.
- May call read-only tools, at most six per turn. It does not send SMS or email, change a price, book, refund, or edit settings.
- After the reply, shows up to three next steps taken from open work: a quote waiting for review, an invoice with a balance, an open escalation. Amounts come from those rows. Approving or rejecting a step is not available yet. Nothing in this phase contacts a customer.
- Stores the transcript text. It does not store audio. Recording stays off.

## Later, not this phase

Memory, learning from approvals, the event worker, quiet-hour holds, push-to-talk, and the cost cap are specified and not wired.

## Words

Internal, short, and specific. No customer-facing legal text. Seeded names stay fictional. Fleet figures in a mock reply are copied from the database, not invented.
