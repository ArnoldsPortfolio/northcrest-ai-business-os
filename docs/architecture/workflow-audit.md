# Workflow audit (W1 to W8)

Run with `python -m pytest tests/test_workflow_audit.py tests/test_chained_scenarios.py`. The audit covers every scenario file in `tests/scenarios/<workflow>/`, so a new scenario is audited the day it is added.

## What is checked

| Claim | How it is checked |
| --- | --- |
| Every gate exists in code and a test asserts it | Each workflow's gates are read from its definition; each must appear in some scenario's `approvals` expectation, be owner/admin only, and expire. |
| No customer message without a consent check | Every `.send(` in a workflow's `workflow.py` is `self._sender.send` (the `ConsentedTexts` wrapper). Every text any scenario produced must have gone through that wrapper. With consent withdrawn for every number, no scenario sends any text. The cash workflow has no send at all. |
| No agent approves its own action | In every scenario, an approval is `approved` only if a person event approved that step. `agent`, `system`, `workflow`, `bot` and `ai` roles are refused (`WorkflowForbidden`) on every open approval. |
| Dry-run sends nothing | Every scenario replayed with only dry-run starts leaves the fake outside world equal to a fresh one (texts, pages, orders, payments, holds, and so on). |

## Chained scenarios (`tests/test_chained_scenarios.py`)

Each workflow keeps its own engine and fake world; a chain shares one clock and passes real outputs along (the booked slot, the assignment, the closed job and requested invoice, the paid invoice, and the customer id).

- (a) missed call, booking, dispatch, job, invoice, payment, review, plan enrollment
- (b) gas smell: page, one safety text, human tasks; no booking, dispatch, offer or any other text to that customer
- (c) summer surge with a sick tech: batch reassignment, deferral, PO and substitution all wait for a person; an emergency is never deferred; no campaign at 92 percent capacity
- (d) disputed invoice and open callback: no reminders; no campaign, review request, plan offer or renewal text to either customer
- (e) vendor bank-detail change: vendor blocked, bill unpaid, marking the call task done without a verification record changes nothing, a dispatcher cannot approve, the owner can after verification

## Found and fixed

- `estimate_and_pricing.refund_gate` was only exercised by an approve event, never asserted as an approval in a scenario. Scenarios 18 and 18b now assert it.

## Known gaps (not fixed, by design or out of scope)

- Chains run on fake worlds. The handoffs between workflows (a dispute on an invoice becoming a customer-level suppression, an open emergency task becoming an open callback) are done by the test passing the right port data. Nothing yet reads the real tables, so in production this depends on the Postgres adapters.
- An open emergency or hazard task suppresses marketing only because it is passed to the marketing workflow as an open callback. Without that input the plan offer for a tune-up would still go out (the chain test found this).
- Public review replies (W7) are public posts, not messages, and have no consent check. They are drafted by template and gated for 3 stars and under.
- The engine checks the approver role. `lead_response` now has routes that pass the session role to `decide`, and its approvals show on the Approvals page. W2 to W8 still have no routes.
- W8 purchase orders, vendor payments and payroll submission are not messages. They are gated (PO over $1,000, every vendor payment, payroll) and no step moves money without an approved gate.
- Postgres adapters, route mounting, worker timers (`resume_all` and sweepers) and dashboards are still not built.
