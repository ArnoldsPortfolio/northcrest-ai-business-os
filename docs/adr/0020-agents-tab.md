# ADR 0020: Agents tab and the department catalog

Date: 2026-12-13
Status: Accepted for this build. Not merged and not deployed.

## Context

The desk already has an Agents screen of journey metrics, and a separate Personal Assistant chat. The owner wants one Agents tab whose first view is that chat, plus department agents and nested sub-agents, each with its own conversation. The catalog has to be data in code so a rename does not need a migration.

## Decision

- `/agents` opens the Personal Assistant chat first. `/assistant` redirects there. The side panel still hides on that route so Listen and the phaser are not doubled. Journey-metric links that are not catalog keys keep the older metrics table.
- `AgentCatalog` in `packages/assistant/northcrest_assistant/agent_catalog.py` is the registry. Departments: Customer Service, Marketing, Sales, Operations, Finance. Each has the sub-agents named in the request. Every agent chats through the existing assistant graph, with its own persona and a tool list.
- Tools that match tables already in Postgres read those rows (leads, quotes, invoices, payments, jobs, appointments, escalations, reviews). Tools for content, ads, social, inventory, and expenses return that the desk does not store them yet. Replies must not invent rows.
- `assistant_threads.agent_key` defaults to `personal-assistant` (revision 0007, after `0006_governance`). `assistant_department_access` stores which departments are on. No row means off. Tenant id is `app_tenant()`. Owner and dispatcher may change it. A turned-off department cannot be chatted with.
- A profile is computed, not seeded: status is disabled, idle, or active from the last thread time; error rate and latency stay null because those are not stored; tasks are open personal-assistant suggestions and recent owner turns, or empty. The personal assistant still receives the governance proposal tools. Department agents stay on their read-only lists. Policy screening uses `personal_assistant` for that agent and the catalog key, with hyphens as underscores, for the others.

## Consequences

- The same Hailey voice path speaks every agent's reply. Voice in still uses browser speech recognition.
- Adding an agent is a catalog entry. Turning a department on is a settings write.
- ADR 0018 is the dispatch calendar. ADR 0019 is self-governance. This decision is 0020 so those stay intact.

## Options considered

- A separate model client per agent. That would copy the key handling and the credit guard. One graph with a persona and a tool filter keeps one pipeline.
