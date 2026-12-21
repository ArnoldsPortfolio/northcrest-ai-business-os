# ADR 0031: Glass home and per-agent personalities

Date: 2026-12-15
Status: Accepted

## Context

Arnold approved the Juice Lab travel-chat reference as the desk home, and cancelled the node canvas the same day. Owners tune the Voice Receptionist, the Personal Assistant, and Sales Follow-up from an orb, not from a graph. The personality record is in [agent personas and avatars](../requirements/agent-personas-and-avatars.md). The tenant still comes only from the session ([ADR 0005](0005-tenant-from-trusted-session.md)).

## Decision

- `/` and a successful sign-in open `/assistant`. That page is the Personal Assistant chat and the first sidebar item, labelled Home. Command Center stays at `/dashboard`. A new owner still lands on `/onboarding` until setup is finished or skipped.
- Fleets, Engineers, and Workflows leave the sidebar. `/fleets` and `/engineers` redirect to `/agents`. The canvas and `WorkflowSpec` stay in the tree for a later cleanup.
- `/agents` shows the three orbs, a tone panel, a status line, and a short feed. The feed reads `agent_activity` through the existing fleet port and the latest workflow run for each of the first few workflows. Engineer rows stay in that feed.
- A personality row is per tenant and agent key. An empty row means the product default. Warmer raises warmth. More formal and more casual move formality. A short descriptor is the role summary. Only an owner can write. The saved note is quoted into the assistant prompt after the constitution and does not override consent or safety.
- The desk shell uses the dark graphite glass tokens. Motion is transform and opacity, and it stops when the person asks for reduced motion.

## Amendment

The Voice Receptionist desk orb and chat persona (`cs-voice-receptionist`) are not on the owner desk. The owner talks to the Personal Assistant inside the desk. Sales Follow-up remains a desk agent. The phone receptionist (`VoiceService`, voice routes, voice settings, call logs, and Settings → Phone receptionist) is unchanged and is not a desk chat.

## Options considered

- Keep Command Center as the page after login. The approved home is the assistant chat.
- Store the tone only in the browser. A personality the model never sees is not the profile in the requirements record.
