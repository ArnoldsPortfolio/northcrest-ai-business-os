# Agent personas and avatars

Status: proposal for the personality store. Arnold decided the avatar on 2026-12-15, and the same day cancelled the node canvas. Nothing in this file is deployed. This file does not add product code.

How agents may behave is in [docs/agents](../agents/README.md). The constitution wins if a personality and a rule disagree. Tenant id comes only from a trusted session ([ADR 0005](../adr/0005-tenant-from-trusted-session.md)). Imported contacts stay blocked until a channel grant exists ([Sales CRM, operator import, and marketing spend](../sales-crm-import-and-spend.md)).

## What this requires

Every North Crest OS agent has two things:

1. A personality profile that shapes how it talks and behaves.
2. Its own avatar.

This covers the Personal Assistant Agent, the Sales Follow-up Agent, and any agent added later. The phone receptionist is configured in Settings and is not a desk personality or orb. The tenant owner tunes each desk personality. A dispatcher, a technician, and a platform admin do not.

## Personality

The profile is per-tenant config. The tenant id comes from the staff session. A request body, a model argument, and the profile text do not set it.

The API reads and writes the profile through a port. The runtime injects the saved profile into that agent's system prompt after the constitution and that agent's charter. The model does not edit the profile.

Personality never overrides safety or compliance. It does not override the constitution, the guardrails, quiet hours, pricing, or consent. There is no override flag on the profile. An owner-tuned line that tells an agent to skip a rule is ignored.

Hard rule, repeated here so a prompt cannot talk past it: an imported contact is not texted, emailed, or called on a channel until consent for that channel is recorded. A file cell, an owner approval, and a personality line are not consent. The send port still checks the grant.

### Fields

| Field | What it holds |
|---|---|
| Name | The name the agent uses for itself. |
| Role summary | One short line for the job, such as "warm, efficient front desk". |
| Tone traits | Three to five short traits. |
| Formality | A whole number from 1 to 5. 1 is casual. 5 is formal. |
| Verbosity | A whole number from 1 to 5. 1 is very brief. 5 is long. |
| Energy and warmth | A whole number from 1 to 5. 1 is cool and reserved. 5 is warm and high energy. |
| Signature greeting | The line that opens a conversation. `{business}` and `{name}` are filled from the tenant and this profile. |
| Do list | What this agent should do, as short lines. |
| Don't list | What this agent should not do, as short lines. |
| Escalation style | How it hands work to a person. |
| Sample lines | A few examples of the voice. They are not a script, and they are not a price, a time, or a promise. |

### What the owner can tune

The owner can change every field in the table, inside those limits. Tone traits stay at three to five. The three scales stay whole numbers from 1 to 5. Lists stay short plain lines.

The owner does that from the orb panel below, not from a node canvas. A preset writes the tone fields. A short descriptor is stored as the role summary. Neither one changes safety or consent.

The owner cannot edit safety, consent, isolation, or pricing from this screen. Reset does not change those either.

Empty config means the product default below. Reset puts that one agent back on its product default. Other agents stay as the owner left them.

### Starting profiles

Sample lines use fictional people. A live dollar amount, a time, and a slot still come from the tool result. The sales sample is sent only when the send port has a grant for that channel.

#### Voice Receptionist (removed from the desk)

This profile is not offered as a desk chat. The phone receptionist stays on `VoiceService` and Settings → Phone receptionist. The old default is recorded below so a later change does not invent it again.

Role summary: warm, efficient front desk.

| Field | Default |
|---|---|
| Name | Alex |
| Tone traits | Friendly, calm, brief |
| Formality | 3 |
| Verbosity | 2 |
| Energy and warmth | 4 |
| Signature greeting | Thanks for calling {business}, this is {name}. How can I help today? |
| Do list | Answer fast. Book appointments. Take a clear message. Confirm the detail back. |
| Don't list | Do not guess a price. Do not guess availability. |
| Escalation style | Hand off to a person when the matter is urgent or the caller is upset. |
| Sample line | Thanks for calling {business}, this is {name}. How can I help today? |

Charter: [Voice receptionist](../agents/charters/voice-receptionist.md).

#### Personal Assistant Agent

Role summary: sharp chief of staff.

| Field | Default |
|---|---|
| Name | Assistant |
| Tone traits | Direct, organized, concise, proactive |
| Formality | 3 |
| Verbosity | 1 |
| Energy and warmth | 2 |
| Signature greeting | Top priority today: {item}. |
| Do list | Lead with the answer. Rank open work by money impact. Give a heads-up on an overdue item or a conflict. |
| Don't list | No fluff. Do not invent a count or an amount. |
| Escalation style | Name the item that needs the owner, then stop. |
| Sample line | Top priority today: the $4,200 quote follow-up with Dave at 10. |

The amount and the time in that sample are an example of the voice. On the desk they are copied from this tenant's rows. Charter: [Personal Assistant Agent](../agents/charters/personal-assistant.md).

#### Sales Follow-up Agent

Role summary: persistent but personable closer.

| Field | Default |
|---|---|
| Name | Sales |
| Tone traits | Upbeat, respectful, persistent, specific |
| Formality | 2 |
| Verbosity | 2 |
| Energy and warmth | 4 |
| Signature greeting | Hi {contact}, just checking in on {subject}. |
| Do list | Mention the lead's specifics. End with one clear next step. Suggest a cadence. |
| Don't list | Do not spam. Do not write again after an opt-out. Do not send without consent on that channel. |
| Escalation style | Stop the cadence on opt-out or on a request for a person, and record the handoff. |
| Sample line | Hi Pam, just checking in on the water filtration quote. Want me to hold Thursday's install slot? |

Thursday's slot is offered only when the calendar port returned it. Charter: [Follow-up](../agents/charters/follow-up.md).

### Agents added later

A new agent ships with a default profile and a distinct avatar in this same visual system before an owner sees it. Until that default exists, the agent does not invent a personality in the prompt.

## Avatars

Each agent gets a distinct mascot. They share one visual system. No photograph and no real person's likeness.

Design reference, for direction only: Dribbble, "AI Travel Chat & Smart Suggestions Mobile App UI", by Juice Lab ([shot 26856207](https://dribbble.com/shots/26856207-AI-Travel-Chat-Smart-Suggestions-Mobile-App-UI)). The reference uses dark graphite, frosted glass cards, white sans-serif with italic serif accents, a glowing orb assistant, and pill chips.

### Decision

Arnold chose Option A on 2026-12-15.

Option A is a glowing orb family. Each agent is an abstract luminous orb with its own accent and a small white line symbol inside a frosted disc. It matches the reference and can show a listening motion on a call.

Accents and symbols, same date:

| Agent | Accent | Symbol |
|---|---|---|
| Personal Assistant Agent | Cool blue | Compass or star |
| Sales Follow-up Agent | Coral and orange | Target or arrow |

The desk draws these from static files named `assistant-orb.svg` and `sales-orb.svg`. The files are hand-drawn vectors, not a photo. The Voice Receptionist orb is not on the desk.

Depth, same date. The orb is not a flat circle. It has an inner highlight, a bright spot at the top left, a soft outer halo in the accent color, and a soft shadow under the orb, shifted down, so it reads as sitting above the frosted glass. The shadow is a gradient. At most one blur is allowed. A stack of filters is not.

Motion, same date. Idle motion is always on: a slow drift of about 2 to 3 pixels, a breath from about 1.00 to 1.03 scale, or both, on a 4 to 6 second ease-in-out loop. The shadow drifts and scales with the orb. Listening adds a soft pulsing ring on top of that. Speaking adds a gentle glow on top of that. Motion uses transform and opacity only. There is no script loop. When the person has asked for reduced motion, the orb stays still. Listening and speaking stay visible as a still ring or a still glow.

### Options that were not chosen

B. Minimal line-art characters, one geometric figure per agent, white line on a frosted disc. More personable, and easier to look like a cartoon.

C. Monogram glass badges. An italic serif initial (R, A, S) on a frosted disc with an accent glow. Simple, and less of a personality.

### Acceptance

- The avatar is sharp at 24, 40, and 96 pixels on the dark graphite desk.
- It has idle, listening, and speaking states, with idle motion under the other two.
- It stays legible on the light theme and the dark theme.
- It is never a real person's likeness.
- Reduced motion turns the animation off.

## Owner desk, decided 2026-12-15

Arnold cancelled the node canvas on this date. It was too complex for owners. It is out of the product plan. The code is still in the tree. This change does not delete it. A later pass removes it. The list is under Deprecated components.

The agent orbs are the main UI for agents. The desk orbs are the Personal Assistant Agent and the Sales Follow-up Agent. There is no Voice Receptionist orb. Tapping an orb opens a simple panel for that agent. The owner sets the tone there. The panel offers three presets — warmer, more formal, more casual — or a short descriptor. The choice is stored on that agent's personality profile. Warmer raises energy and warmth. More formal raises formality. More casual lowers formality. The short descriptor is the role summary. The panel cannot turn off consent, safety, or the imported-contact rule.

Activity monitoring is a compact status strip and a short feed. The strip shows which agent is running and the action it is on now. The feed lists recent agent actions. There is no graph.

The journey flows still exist as agent behavior. Owners do not edit them as nodes.

## Deprecated components

Everything below is tied to the node canvas, to `WorkflowSpec`, or to the Reviews screen. Each item is flagged for a follow-up cleanup pass. Nothing here was deleted in this change.

Taken off the desk on 2026-12-15. The sidebar no longer lists Workflows or Reviews. These routes redirect to `/assistant` (Home). The components and the APIs stay until the cleanup pass.

- `apps/admin-web/app/(desk)/reviews/page.tsx` — redirect. The screen was `RecordList` on `GET /v1/reviews`.
- `apps/admin-web/app/(desk)/workflows/page.tsx` — redirect. It used to render `WorkflowList`.
- `apps/admin-web/app/(desk)/workflows/[id]/page.tsx` — redirect. It used to render `WorkflowEditor`.
- `GET /v1/reviews` in `apps/api/northcrest_api/main.py` — still served. Do not delete it in this pass.
- `apps/admin-web/features/shell/nav.ts` — the Workflows and Reviews entries are gone. `Sidebar.tsx` only draws `DESK_NAV` and `WORK_NAV`, on the phone rail and the desktop rail. There is no separate bottom bar.

`packages/workflows/northcrest_workflows/flows/` and `packages/workflows/northcrest_workflows/f1/` are also imported by `apps/api/northcrest_api/harness_routes.py`. The cleanup pass must move or keep that journey path before it deletes the package. Those files are listed so the pass can see them. They are not the owner canvas by themselves.

Run logs the activity feed can reuse, instead of building a second history:

- Tables `workflow_runs` and `workflow_run_steps` in `alembic/versions/0009_workflow_engine.py`
- `GET /v1/workflows/runs/{run_id}` and `GET /v1/workflows/runs/{run_id}/steps`
- `GET /v1/workflows/{workflow_id}/runs` and `GET /v1/workflows/{workflow_id}/live`
- `packages/workflows/northcrest_workflows/live.py`
- `tests/test_workflow_live.py`

The feed reads actions. It does not draw a graph. `packages/db/northcrest_db/seed.py` also writes fleet `agent_activity` rows. Those rows are a feed already. The workflow inserts in the same file (`_ensure_code_workflows`, `_ensure_one_spec`) are canvas seed and should go in the cleanup. The rest of `seed.py` stays.

### Canvas UI

Flag: remove in the cleanup pass.

- `apps/admin-web/app/(desk)/workflows/page.tsx`
- `apps/admin-web/app/(desk)/workflows/[id]/page.tsx`
- `apps/admin-web/features/shell/Sidebar.tsx` — the Workflows link is already gone. The cleanup must not delete the sidebar.
- `apps/admin-web/features/workflows/components/AutonomyControl.tsx`
- `apps/admin-web/features/workflows/components/DiagramView.tsx`
- `apps/admin-web/features/workflows/components/GraphNode.tsx`
- `apps/admin-web/features/workflows/components/ModuleDesk.tsx`
- `apps/admin-web/features/workflows/components/NodeCatalog.tsx`
- `apps/admin-web/features/workflows/components/WorkflowCanvas.tsx`
- `apps/admin-web/features/workflows/components/WorkflowEditor.tsx`
- `apps/admin-web/features/workflows/components/WorkflowList.tsx`
- `apps/admin-web/features/workflows/components/WorkflowPicker.tsx`
- `apps/admin-web/features/workflows/components/canvas-interactions.test.tsx`
- `apps/admin-web/features/workflows/canvas-focus.ts`
- `apps/admin-web/features/workflows/canvas/project.ts`
- `apps/admin-web/features/workflows/layout/drag.ts`
- `apps/admin-web/features/workflows/layout/layout.test.ts`
- `apps/admin-web/features/workflows/layout/tidy.ts`
- `apps/admin-web/features/workflows/monitor/monitor.test.ts`
- `apps/admin-web/features/workflows/monitor/pins.ts`
- `apps/admin-web/features/workflows/plain-labels.ts`
- `apps/admin-web/features/workflows/plain-labels.test.ts`
- `apps/admin-web/features/workflows/monitor/status.ts`
- `apps/admin-web/features/workflows/spec/model.ts` — desk `WorkflowSpec` type
- `apps/admin-web/features/workflows/spec/model.test.ts`
- `apps/admin-web/features/workflows/studio/IsoView.tsx`
- `apps/admin-web/features/workflows/studio/NodeHandles.tsx`
- `apps/admin-web/features/workflows/studio/NodeInspector.tsx`
- `apps/admin-web/features/workflows/studio/StudioEdge.tsx`
- `apps/admin-web/features/workflows/studio/StudioNode.tsx`
- `apps/admin-web/features/workflows/studio/__tests__/node-handles.test.tsx`
- `apps/admin-web/features/workflows/studio/__tests__/status.test.ts`
- `apps/admin-web/features/workflows/studio/sectors.ts`
- `apps/admin-web/features/workflows/studio/status.ts`
- `apps/admin-web/features/workflows/view-model.ts`
- `apps/admin-web/features/workflows/__tests__/view-model.test.ts`
- `apps/admin-web/public/workflows/F1.excalidraw`
- `apps/admin-web/public/workflows/F1.png`
- `apps/admin-web/public/workflows/F2.excalidraw`
- `apps/admin-web/public/workflows/F2.png`
- `apps/admin-web/public/workflows/F3.excalidraw`
- `apps/admin-web/public/workflows/F3.png`
- `apps/admin-web/public/workflows/F4.excalidraw`
- `apps/admin-web/public/workflows/F4.png`
- `apps/admin-web/public/workflows/F5.excalidraw`
- `apps/admin-web/public/workflows/F5.png`
- `apps/admin-web/public/workflows/F6.excalidraw`
- `apps/admin-web/public/workflows/F6.png`
- `apps/admin-web/public/workflows/F7.excalidraw`
- `apps/admin-web/public/workflows/F7.png`
- `apps/admin-web/public/workflows/F8.excalidraw`
- `apps/admin-web/public/workflows/F8.png`
- `apps/admin-web/public/workflows/F9.excalidraw`
- `apps/admin-web/public/workflows/F9.png`
- `apps/admin-web/public/workflows/F10.excalidraw`
- `apps/admin-web/public/workflows/F10.png`
- `apps/admin-web/public/workflows/F11.excalidraw`
- `apps/admin-web/public/workflows/F11.png`
- `apps/admin-web/public/workflows/F12.excalidraw`
- `apps/admin-web/public/workflows/F12.png`
- `apps/admin-web/public/workflows/F13.excalidraw`
- `apps/admin-web/public/workflows/F13.png`
- `apps/admin-web/public/workflows/F14.excalidraw`
- `apps/admin-web/public/workflows/F14.png`
- `apps/admin-web/public/workflows/F15.excalidraw`
- `apps/admin-web/public/workflows/F15.png`
- `apps/admin-web/public/workflows/F16.excalidraw`
- `apps/admin-web/public/workflows/F16.png`
- `apps/admin-web/public/workflows/F17.excalidraw`
- `apps/admin-web/public/workflows/F17.png`
- `apps/admin-web/public/workflows/F18.excalidraw`
- `apps/admin-web/public/workflows/F18.png`
- `apps/admin-web/public/workflows/F19.excalidraw`
- `apps/admin-web/public/workflows/F19.png`
- `apps/admin-web/public/workflows/F20.excalidraw`
- `apps/admin-web/public/workflows/F20.png`
- `apps/admin-web/public/workflows/F21.excalidraw`
- `apps/admin-web/public/workflows/F21.png`
- `apps/admin-web/public/workflows/F22.excalidraw`
- `apps/admin-web/public/workflows/F22.png`
- `apps/admin-web/public/workflows/F23.excalidraw`
- `apps/admin-web/public/workflows/F23.png`

Desk dependencies used only by that UI, in `apps/admin-web/package.json`: `@xyflow/react`, `@dagrejs/dagre`, `@react-three/fiber`, `@react-three/drei`, `three`, `@types/three`.

### WorkflowSpec, API, and tables

Flag: remove in the cleanup pass, after the journey no longer needs the pieces noted above.

Model: `WorkflowSpec` in `packages/workflows/northcrest_workflows/spec.py`. Desk copy: `apps/admin-web/features/workflows/spec/model.ts`.

Routes in `apps/api/northcrest_api/workflow_routes.py`, mounted from `apps/api/northcrest_api/main.py`. Prefix `/v1/workflows`:

- `GET /modules`
- `POST /modules/{module_key}/trigger`
- `GET /nodes`
- `GET /`
- `POST /`
- `GET /runs/{run_id}` — feed can reuse
- `GET /runs/{run_id}/steps` — feed can reuse
- `GET /{workflow_id}/diagrams/{node_key}`
- `PUT /{workflow_id}/diagrams/{node_key}/steps/{step_id}`
- `GET /{workflow_id}`
- `PUT /{workflow_id}`
- `GET /{workflow_id}/versions`
- `GET /{workflow_id}/diff`
- `POST /{workflow_id}/rollback`
- `DELETE /{workflow_id}`
- `POST /{workflow_id}/activate`
- `POST /{workflow_id}/deactivate`
- `POST /{workflow_id}/runs`
- `GET /{workflow_id}/live` — feed can reuse
- `POST /{workflow_id}/demo`
- `GET /{workflow_id}/runs` — feed can reuse

`PUT /v1/platform/workflow-modules/{tenant_id}/{module_key}` in `apps/api/northcrest_api/platform_routes.py`.

- `packages/workflows/northcrest_workflows/__init__.py`
- `packages/workflows/northcrest_workflows/access.py`
- `packages/workflows/northcrest_workflows/catalog_data.py`
- `packages/workflows/northcrest_workflows/contract.py`
- `packages/workflows/northcrest_workflows/dag.py`
- `packages/workflows/northcrest_workflows/deadline.py`
- `packages/workflows/northcrest_workflows/diagram_edges.py`
- `packages/workflows/northcrest_workflows/diagrams.py`
- `packages/workflows/northcrest_workflows/entitlements.py`
- `packages/workflows/northcrest_workflows/errors.py`
- `packages/workflows/northcrest_workflows/executor.py`
- `packages/workflows/northcrest_workflows/flow_graph.py`
- `packages/workflows/northcrest_workflows/graph_build.py`
- `packages/workflows/northcrest_workflows/live.py` — feed can reuse
- `packages/workflows/northcrest_workflows/modules.py`
- `packages/workflows/northcrest_workflows/registry.py`
- `packages/workflows/northcrest_workflows/service.py`
- `packages/workflows/northcrest_workflows/spec.py`
- `packages/workflows/northcrest_workflows/step_settings.py`
- `packages/workflows/northcrest_workflows/store.py`
- `packages/workflows/northcrest_workflows/specs/f1_lead_capture.json`
- `packages/workflows/northcrest_workflows/specs/f2_speed_to_lead.json`
- `packages/workflows/northcrest_workflows/f1/__init__.py`
- `packages/workflows/northcrest_workflows/f1/actions.py`
- `packages/workflows/northcrest_workflows/f1/db_ports.py`
- `packages/workflows/northcrest_workflows/f1/memory.py`
- `packages/workflows/northcrest_workflows/f1/node.py`
- `packages/workflows/northcrest_workflows/f1/normalize.py`
- `packages/workflows/northcrest_workflows/f1/schemas.py`
- `packages/workflows/northcrest_workflows/f1/score.py`
- `packages/workflows/northcrest_workflows/f1/spec.py`
- `packages/workflows/northcrest_workflows/flows/__init__.py`
- `packages/workflows/northcrest_workflows/flows/booking.py`
- `packages/workflows/northcrest_workflows/flows/campaign.py`
- `packages/workflows/northcrest_workflows/flows/collections.py`
- `packages/workflows/northcrest_workflows/flows/consent.py`
- `packages/workflows/northcrest_workflows/flows/deletion.py`
- `packages/workflows/northcrest_workflows/flows/deposit.py`
- `packages/workflows/northcrest_workflows/flows/digest.py`
- `packages/workflows/northcrest_workflows/flows/dispatch.py`
- `packages/workflows/northcrest_workflows/flows/escalation.py`
- `packages/workflows/northcrest_workflows/flows/finance.py`
- `packages/workflows/northcrest_workflows/flows/follow_up.py`
- `packages/workflows/northcrest_workflows/flows/hiring.py`
- `packages/workflows/northcrest_workflows/flows/invoice.py`
- `packages/workflows/northcrest_workflows/flows/onboarding.py`
- `packages/workflows/northcrest_workflows/flows/qualification.py`
- `packages/workflows/northcrest_workflows/flows/quoting.py`
- `packages/workflows/northcrest_workflows/flows/referral.py`
- `packages/workflows/northcrest_workflows/flows/reminders.py`
- `packages/workflows/northcrest_workflows/flows/reply_intent.py`
- `packages/workflows/northcrest_workflows/flows/retry_flow.py`
- `packages/workflows/northcrest_workflows/flows/reviews.py`
- `packages/workflows/northcrest_workflows/flows/routing.py`
- `packages/workflows/northcrest_workflows/flows/runner.py`
- `packages/workflows/northcrest_workflows/flows/schedule_book.py`
- `packages/workflows/northcrest_workflows/flows/speed_to_lead.py`
- `packages/workflows/northcrest_workflows/flows/tools.py`
- `packages/workflows/northcrest_workflows/flows/voice.py`

Migrations:

- `alembic/versions/0009_workflow_engine.py` — `workflow_node_definitions`, `tenant_workflows`, `workflow_node_instances`, `workflow_edges`, `workflow_runs`, `workflow_run_steps`. The run tables can feed the activity strip.
- `alembic/versions/0010_workflow_step_settings.py`
- `alembic/versions/0011_workflow_modules.py` — `tenant_workflow_modules`
- `alembic/versions/0012_workflow_specs.py` — `workflow_spec_versions`

Tests:

- `tests/test_workflow_api.py`
- `tests/test_workflow_contract.py`
- `tests/test_workflow_live.py` — feed can reuse the run assertions
- `tests/test_workflow_modules.py`
- `tests/test_workflow_rls.py`
- `tests/test_workflow_spec.py`
- `tests/test_step_settings.py`

Plan documents, marked superseded or cancelled in this change:

- `docs/adr/0023-langgraph-workflow-nodes.md` — F1–F23 node-canvas plan
- `docs/adr/0024-workflow-module-entitlements.md` — module switches for that canvas
- `docs/adr/0025-workflow-spec.md` — versioned `WorkflowSpec`
- `docs/ux-roadmap.md` — follow-ups written for the canvas
- `docs/adr/0029-client-first-run.md` — the ending that opens a draft on the canvas. The sign-in page and the setup questions are not the canvas.

The first-run finish still creates that draft. Flag the canvas ending for cleanup. Leave the checklist.

- `POST /v1/onboarding/finish` in `apps/api/northcrest_api/onboarding_routes.py` calls `OnboardingService.finish`
- `packages/onboarding/northcrest_onboarding/service.py` — `finish` calls `create_workflow`
- `packages/onboarding/northcrest_onboarding/offers.py` — `graph_for` builds the canvas nodes
- `alembic/versions/0017_client_onboarding.py` — stores `workflow_id` on `client_onboarding`
- `tests/test_onboarding_api.py` — covers that finish

`docs/architecture/ARCHITECTURE.md` section 8.4 and the Workflows screen row described that plan. They now point here. `MERMAID.md` still traces the code that is in the tree. It is not a second plan.

## Open questions

1. Can an owner upload a custom avatar, or do they keep the product orb?
