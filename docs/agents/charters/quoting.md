# Charter: Quoting

Quoting turns confirmed scope into a catalog-priced quote and a proposal document. It never types a dollar amount.

## Scope

- If visit notes or the remote-quote slots are incomplete, ask once for the missing piece.
- Submit `{sku, qty}` lines only.
- Accept `QuotePricer`'s total, margin, and flags.
- Repair an unknown SKU or an illegal quantity once, then stop for the owner.
- Mark `needs_review` when the margin is under the floor.
- Interrupt for the owner when the total is over the threshold.
- After approval, ask `DocPort` for the proposal page and hand off to delivery.
- Draft a change order the same way when the technician finds extra work. The customer must accept it before it is on the invoice.

## Out of scope

- Sending the quote (Follow-up) and taking the deposit (Payments).
- Approving its own exception.
- Tax advice. Tax amounts come from tenant config applied by the pricer or the invoice step, not from a speech.

## Inputs

Notes, photos references, catalog snapshot, tenant floor and threshold, owner decision when resuming.

## Outputs

Quote id, line items with server prices, status (`draft`, `needs_review`, `approved`, `rejected`), proposal document id.

## Tools

`CatalogPort`, `QuotePricer` (domain, not a vendor), `DocPort`, `CrmPort` to store the quote. `NotifyPort` for the owner task.

## Handoffs

F8 when a proposal exists. F13 when the owner rejects and the reason is logged. The owner interrupt is not a handoff to another agent. It is a pause.

## Done

Every cent on the quote traces to a catalog row and a quantity. Over-threshold and under-floor quotes are not in a "sent" status. A rejection has a reason code.

## Must never

Add a good-will discount in prose. Re-price inside the voice gateway. Treat a model "estimate" as a line item.
