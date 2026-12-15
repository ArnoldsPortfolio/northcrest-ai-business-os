# ADR 0023: F-nodes are a LangGraph contract, and run rows are the checkpoint

Date: 2026-12-14
Status: **Superseded/Cancelled** on 2026-12-15. The F1–F23 node canvas is out of the product plan. It was too complex for owners. The decision is [Agent personas and avatars](../requirements/agent-personas-and-avatars.md). The text below is the old decision. It is not the plan. The code it names stays until a cleanup pass.

## Context

The desk needs a canvas where a tenant runs one F-node or chains several. The value lives in the node. The platform supplies the graph and the wiring. LangGraph is already the journey harness in [ADR 0004](0004-langgraph-brain-and-voice-gateway.md). [ADR 0008](0008-conversation-state-and-checkpoints.md) says relational rows win when they disagree with a checkpoint blob.

The supervisor catalog in `packages/agents` compiles all 23 flows with the longer node ids from the earlier encoding. The diagram specs use short ids (`s`, `n1`, `d1`). Those two graphs are not the same object. The canvas needs the diagram ids. The supervisor tests still require the longer ids.

LangGraph 0.2 refuses a node whose name is also a state key. The supervisor catalog has ten of those names (`tenant_found`, `live_call`, and others). LangGraph 1.0.0 compiles that catalog.

## Decision

- A `WorkflowNode` has an id (F1–F23), name, version, Pydantic input, output, and config, a failure policy, and `build_graph()`. A handoff node writes a typed target, reason, and channel. It does not start the next F-node. A canvas edge is that handoff made into a real connection once the next node is runnable.
- F2–F23 register from the diagram metadata (name, department, ports, handoffs) and are not runnable. Adding one later is a new module plus `runnable=True`. The executor does not grow a branch per flow.
- The registry syncs those definitions into `workflow_node_definitions` for the session tenant. The table follows the 0007 pattern: `tenant_id`, a key, forced RLS, soft delete. It does not write `assistant_department_access`. That table means the owner turned a desk department on. An inserted row would look like saved department state.
- A tenant workflow is a versioned `WorkflowSpec` ([ADR 0025](0025-workflow-spec.md)). Instance rows are rewritten from that spec. A draft may include a step that cannot run yet. Activate still rejects it, a cycle, a self-edge, an unknown node, and an edge whose target required fields are missing from the source output. Activate also requires exactly one start node when the spec is a graph of F-nodes.
- The executor runs the active graph in topological order. Each canvas node is one step. The node's output is validated as the next node's input. Attempts are separate transactions. Retries use exponential backoff outside the connection. Exhaustion marks the run `dead_letter` and records a handoff to F23. F23's graph is not executed.
- Run and step rows are the record of the run. We do not install LangGraph's Postgres checkpointer. Its tables are not tenant-scoped with our RLS and soft-delete rules, F1 does not pause in the middle of the graph, and ADR 0008 already says the row wins. Timeouts are cooperative at each action because the step holds the tenant connection.
- Package pins: `langgraph==1.0.0`, `langchain-core==1.9.4`, and the 1.0 split packages `langgraph-checkpoint==2.1.2`, `langgraph-prebuilt==1.0.13`, `langgraph-sdk==0.2.15`. No other new product dependency. `@xyflow/react` is pinned in the desk lockfile for the canvas.
- F1's graph uses the diagram node ids and the ports named on the diagram. The default adapters read this tenant's rows. Tests use an in-memory adapter. There is no model call and no network.

## Options considered

- Rebuild F1 inside the supervisor catalog under the short ids. That renames nodes the journey tests already assert.
- Use the LangGraph Postgres checkpointer as the run log. It would not enforce this product's RLS.
- Stay on LangGraph 0.2. The existing catalog does not import.

## Consequences

- A chain such as F1 to F2 can be saved on a draft. Activate rejects it while F2 cannot run. When F2 is runnable, the edge is accepted only if F1's output covers F2's required input.
- A crashed process can leave a run in `running`. The idempotency key then returns that row instead of starting again.
- A cooperative timeout does not cancel a query that is already in flight.
- Assumptions that the diagrams do not draw are listed in the pull request. The preliminary score on create is explicitly a placeholder until F4.
