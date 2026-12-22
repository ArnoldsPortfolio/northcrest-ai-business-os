# ADR 0004: LangGraph is the brain, the OpenAI Agents SDK speaks

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review. The live SignalWire receptionist does not follow the TypeScript gateway in this ADR. That path is [ADR 0037](0037-streaming-voice-receptionist.md): the media stream runs inside the API, with four caller tools and no Personal Assistant access.

## Context

Two kinds of work are easy to tangle. One is the customer journey: branching flows, human approval, retries, and a database. The other is a live phone call: greeting, barge-in, turn taking, and a voice. The flows are specified as LangGraph subgraphs. The voice layer is specified as a chat supervisor on the OpenAI Agents SDK.

The reference forks (`langgraph`, `openai-agents-python`, `openai-agents-js`) are how we study behavior. The running system depends on the published packages, pinned, and does not vendor those repositories.

## Decision

- The brain is Python LangGraph. One supervisor graph re-enters at `START` on every turn. It routes on `active_agent` and on an explicit handoff command. Each of F1–F23 is its own compiled subgraph. A handoff sets the next flow and returns to the supervisor. Nodes in one flow do not connect to nodes in another flow.
- Action nodes do one thing and call one port. Decision functions are pure: they read state and return a label. They do not call a port or a model.
- Human steps interrupt the graph. The staff decision resumes that thread.
- Loop guards (steps, tool calls, mutations, clarifications, retries) live in the supervisor and in domain code. When the budget is spent, the supervisor enters F23.
- The voice gateway is TypeScript. One realtime agent per call greets, collects one detail at a time, and confirms it. Every consequential question or tool request is a structured call to the brain. The gateway never opens a database connection.
- When `OPENAI_API_KEY` is set, the gateway builds that realtime agent with the OpenAI Agents SDK (`RealtimeAgent`, chat-supervisor pattern). When it is not set, a mock session runs the same collect / confirm / delegate loop so the inbox and the tests work.
- The Python OpenAI Agents SDK is behind `ModelPort` for a specialist that needs help drafting words. Scoring, prices, consent, and booking conflicts are domain code, not model output. The speed-to-lead webhook does not call a model.

## Options considered

- Put the whole journey inside the realtime voice agent. Tool calls become the system of record, and text leads, the worker, and the staff UI have no graph to resume.
- Put voice inside the Python process. One runtime, and a thicker process that mixes audio with tenant data.
- The split keeps audio at the edge and the 23 flows in one testable graph.

## Consequences

- Conversation-flow tests drive the subgraphs with mock ports and do not need a microphone or an API key.
- The voice gateway and the brain share a schema for delegate requests and results (`packages/contracts`).
- Specialists return schema-checked objects. Free text from a model does not become a price, a tenant id, or a consent flag.
- Package versions are pinned at build time. Forks stay upstream references.
