# Agent personas and avatars

Status: proposal for the personality store. Arnold decided the avatar on 2026-12-15. Nothing in this file is deployed. This file does not add product code.

How agents may behave is in [docs/agents](../agents/README.md). The constitution wins if a personality and a rule disagree. Tenant id comes only from a trusted session ([ADR 0005](../adr/0005-tenant-from-trusted-session.md)). Imported contacts stay blocked until a channel grant exists ([Sales CRM, operator import, and marketing spend](../sales-crm-import-and-spend.md)).

## What this requires

Every North Crest OS agent has two things:

1. A personality profile that shapes how it talks and behaves.
2. Its own avatar.

This covers the Voice Receptionist, the Personal Assistant Agent, the Sales Follow-up Agent, and any agent added later. The tenant owner tunes each personality. A dispatcher, a technician, and a platform admin do not.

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

The owner cannot edit safety, consent, isolation, or pricing from this screen. Reset does not change those either.

Empty config means the product default below. Reset puts that one agent back on its product default. Other agents stay as the owner left them.

### Starting profiles

Sample lines use fictional people. A live dollar amount, a time, and a slot still come from the tool result. The sales sample is sent only when the send port has a grant for that channel.

#### Voice Receptionist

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
| Voice Receptionist | Soft amber and gold | Headset or phone |
| Personal Assistant Agent | Cool blue | Compass or star |
| Sales Follow-up Agent | Coral and orange | Target or arrow |

The desk draws these from static files named `receptionist-orb.svg`, `assistant-orb.svg`, and `sales-orb.svg`. The files are hand-drawn vectors, not a photo.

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

## Open questions

1. Can an owner upload a custom avatar, or do they keep the product orb?
