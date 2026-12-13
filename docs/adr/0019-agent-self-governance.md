# ADR 0019: Agent self-governance

Date: 2026-12-13
Status: Accepted for this build. Not merged and not deployed.

## Context

The governing documents in `docs/agents` were not loaded by any agent. Fleet flows F1–F23 are deterministic graphs with no model call. The Personal Assistant Agent had the only runtime prompt, and it did not include the constitution. `audit_log` was never written. Tool results could be replayed without the data label. There was no cost cap, no kill switch, no per-role tool check, and the worker role bypassed row-level security so it could scan the outbox.

Arnold asked for one policy set that every agent follows, including future department agents. Agents must learn from mistakes only by proposing rules. The owner approves. An action that later violates policy must be retracted when a compensating action exists.

## Decision

`packages/governance` is the shared policy package. Agents and the assistant may import it. It does not import them, adapters, or the database.

- Alembic `0006_governance` adds tenant-scoped tables for policy versions, documents, runs, decisions, verdicts, violations, banned terms, lessons, eval cases, controls, usage charges, owner alerts, and quarantine. Each table forces row-level security on `tenant_id = app_tenant()`.
- Version 1 is the constitution, the guardrails, the conditional behavior, and each charter, read from `docs/agents`. The package build ships that directory inside `northcrest_governance`. The owner adds an SOP or a policy from `POST /v1/governance/policies` and the Settings page. That writes a new version. Approving a lesson does the same and writes an eval case. A rule that would loosen consent, isolation, or safety is rejected.
- `PolicyEngine` decides allow, require approval, or deny before an action runs. Fleet nodes in `compiler.py` skip the handler when the verifier does not pass. The assistant prompt is the policy text, constitution first and that agent's charter last.
- `DeterministicVerifier` checks schema, policy, grounding, banned terms, role, tenant match, and the cost cap. `ModelJudgeVerifier` is optional and is a separate model call. A composite keeps the stricter verdict.
- `RuleThreatScreen` screens untrusted input. A `ThreatClassifier` may only tighten the result. Quarantine is a per-tenant queue. Text is wrapped with the data label, and that label is kept when a tool result is replayed.
- Retraction cancels a held or booked appointment, cancels a pending outbox row, or voids a draft quote. Anything else is marked unretractable and the owner is alerted.
- `redact_prompt` also strips emails, SSNs, labeled bank and routing numbers, and street addresses.
- The monthly cost cap defaults to 100.00 until the owner changes it. Token rates default to 0. `assistant_messages.cost_amount` and `usage_charges` store the computed amount.
- `northcrest_worker` is `NOBYPASSRLS`. `claim_pending_outbox` is the only cross-tenant read, and it returns ids. The worker then sets the tenant and updates that row under RLS.

The desk Settings page is owner-only. Dispatchers and technicians receive 403 on `/v1/governance`.

## Consequences

A journey records the policy version on each hop and a verdict for each action. Tests in `tests/test_governance_evals.py` cover injection, banned terms, deny, retraction, approval, tenant isolation, the kill switch, the cost cap, the verifier, and each threat class. GitHub Actions runs pytest, Vitest, and an API image import. Nothing in this change is deployed.

The API image installs the Python distribution and does not keep the git tree. `docs/agents` remains the source. The setuptools build copies that directory into `northcrest_governance` so the catalog can read it from package data. `NORTHCREST_DOCS_ROOT` is the next place, then the repository tree. The worker and the agent containers use `Dockerfile.api`, so they get the same copy. `Dockerfile.voice` does not load these files.
