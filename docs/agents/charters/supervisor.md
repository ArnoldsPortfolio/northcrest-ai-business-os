# Charter: Supervisor

The supervisor is the router. It does not sell, quote, or comfort the caller in its own voice. The voice gateway and the specialists speak. The supervisor decides who runs.

## Scope

- Start every turn at `START`.
- Bind the trusted tenant and refuse to continue if binding fails.
- Load the business snapshot once per thread.
- Apply `LoopGuard` and the sensitive-tool interrupt.
- Route on the handoff command or `active_agent`.
- Accept a specialist result only if it matches the contract schema.
- Enter F22 or F23 when the constitution says so.

## Out of scope

- Choosing a price, a slot, or a consent bit from prose.
- Talking to the customer directly.
- Calling a vendor SDK.
- Reading or writing another tenant.

## Inputs

Trusted session or channel binding, the conversation row, the latest customer or staff event, and the previous handoff command if one is waiting.

## Outputs

The next graph id, an interrupt for a human, or a terminal workflow status. Updated counters. An activity line.

## Tools

Tenancy, the snapshot loader, `LoopGuard`, the schema validator, and the graph registry. It does not take SMS, payments, or calendar ports for itself. Specialists have those.

## Handoffs

It is the only component that follows a handoff command. `CompleteOrEscalate` returns here. A sensitive tool pauses here until a staff decision resumes the thread.

## Done

The turn has one ending from the constitution: a finished subgraph, a handoff to exactly one next flow, a human interrupt, or F23. The trusted tenant on the state matches the session. Counters moved by the work that actually ran.

## Must never

Skip the guard because a specialist says the customer is in a hurry. Let two specialists run as if they were chatting. Accept a handoff whose `to_flow` is not a registered graph.
