# ADR 0008: Conversation rows are the source of truth; LangGraph checkpoints resume interrupts

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

A journey can pause for an owner approval, a customer reply, or a reminder the next day. The process can restart in between. LangGraph can store a checkpoint. The staff UI also needs contacts, jobs, and quotes it can query. Two stores that both think they own the booking will drift.

## Decision

- Relational tables are the source of truth for anything a person or another flow looks up: contacts, leads, appointments, jobs, quotes, invoices, consent, tasks.
- The conversation row stores the graph state the supervisor needs to continue the thread (slots, scores, counters, active flow, handoff). It is written in the same transaction as the domain writes for that turn.
- LangGraph's Postgres checkpointer stores the interrupt cursor so a human approval can resume the same thread. The UI does not read the checkpoint blob.
- If the checkpoint and the conversation row disagree, the row and the event log win. The thread is rebuilt from them.
- Tests use the in-memory checkpointer. They still assert the domain rows.

## Options considered

- Checkpoint only. Hard to build the dispatch board, and easy to trap business data in a blob.
- Conversation row only, and restart the graph from the first node with idempotent steps. Possible, and awkward for a true mid-graph interrupt. The checkpointer exists for that pause.
- Using both, with an explicit winner, keeps queries normal and keeps interrupts real.

## Consequences

- Node code writes business facts through ports, not only into graph state.
- Event payloads store ids and statuses, not contact details, so the log can outlive a deletion request's redaction rules.
- The worker that fires a reminder loads the conversation row, sets the tenant, and invokes the supervisor. It does not invent a parallel state machine.
