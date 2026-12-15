# ADR 0025: One versioned workflow spec for code and the canvas

Date: 2026-12-15
Status: **Superseded/Cancelled** on 2026-12-15. The node canvas is out of the product plan. It was too complex for owners. The decision is [Agent personas and avatars](../requirements/agent-personas-and-avatars.md). The text below is the old decision. It is not the plan. The code it names stays until a cleanup pass.

## Context

The desk canvas and the Python engine were about to keep two graphs: diagram steps on the screen, and F-node rows the runner executes. A save could update one and leave the other behind. Lead capture is also defined in code (`F1_STEPS`). That definition has to stay the same document the desk seeds and opens.

Speed-to-lead needs a send rule that is not a company-wide switch. The first-touch template goes out on its own after the emergency check is clear. An AI-written reply waits for a person.

## Decision

- A workflow is a `WorkflowSpec`: a key, a name, nodes, edges, and per-node config and policy. `WorkflowSpecAdapter` is the only translation between code and that document. `packages/workflows/northcrest_workflows/spec.py` exports the code flows and loads lead capture back into engine steps.
- Postgres stores each save as a row in `workflow_spec_versions` (migration `0012_workflow_specs`). The row has the version, a SHA-256 of the canonical JSON, and the spec. The tenant id is `app_tenant()` from the session. A body tenant id is ignored.
- The canvas and the engine both read that row. On a lead-capture spec, the runner compiles the steps from the spec for that run. Instance rows in `workflow_node_instances` are rewritten from the spec in the same transaction. They are a projection for the existing F-node runner, not a second definition.
- Seed loads the checked-in JSON under `packages/workflows/northcrest_workflows/specs/`. `tests/test_workflow_spec.py` fails when that JSON disagrees with a fresh export. Changing `F1_STEPS` or the speed-to-lead policy without updating the JSON fails CI.
- Every save sends `base_version`. If a newer version exists, the API returns 409 and does not write. The desk says the workflow changed elsewhere and offers Reload or Compare. Rollback appends a new version that copies an older spec. History is not rewritten.
- A platform admin may create and save workflows only for the session tenant, the same boundary as an owner. Module entitlements stay on the platform route.
- A draft may contain a step that cannot run yet, including F2–F23. Activate and run still reject those steps. Lead capture is the flow the engine runs.
- Speed-to-lead policy is on the step, not on the tenant. On the F2 spec, step `a4` (send the reply within 60 seconds) is `autonomy: auto`, `sends: template`, `after_node: d2`, `after_result: clear`. Step `d2` is the emergency-keyword check. Step `a3` (draft the reply) is `autonomy: ask`, `sends: model`. A model reply cannot be set to auto. The desk shows that rule on the selected step.

## Options considered

- Keep the code graph and the canvas graph separate and sync them with a job. They would drift the moment one side saved.
- Store only positions in the spec and leave behavior in code. The canvas could not be the document the engine runs.
- Last-write-wins on save. A stale desk would erase a newer edit with no signal.
- One tenant-wide "approve all texts" flag. The template send and the model reply would be forced into the same mode.

## Consequences

- A position-only edit still bumps the version the engine reads. That is the cost of one document.
- Tenant edits do not rewrite `F1_STEPS`. The seeded file is the code snapshot. A company's later versions are their own.
- The runner still compiles through the lead-capture step compiler. Speed-to-lead is stored and editable and does not run.
- The desk opens every canvas in monitor mode so an owner watches the saved spec instead of forking it. Edit (drag, tidy, delete, autonomy, save) is on screen only for a platform admin. The API still accepts a save from an owner or a dispatcher. That keeps one writer on the desk without taking the existing manager routes away. Live step color is read from the latest `workflow_runs` row for that workflow. A demo run is a real row with `input.demo` set, left in `running`, and it names `current_step`. It is not a timer in the browser.
- A 409 leaves the caller's draft on screen. Nothing is merged for them.
- Rollback does not delete the versions in between. The next version is a copy of the chosen one.
- Floats in positions are rounded to two decimals so a hash does not change from noise.
