# Agent governing documents

These files say how the product's agents behave. They are separate from the architecture on purpose. The architecture says how the system is built. These say what an agent may do, say, remember, and hand off.

`packages/governance` loads the constitution, the guardrails, the conditional behavior, and each charter into the tenant's policy set. The files in this directory stay the source. The package build copies them into `northcrest_governance` so an installed image can read them without the git tree. `NORTHCREST_DOCS_ROOT` is the next place when that copy is absent. Agents do not rewrite them. The owner can add an SOP or a policy, and can approve a lesson, which becomes a new policy version.

Read [CONSTITUTION.md](CONSTITUTION.md) first. A charter may narrow a role. It may not weaken the constitution.

| File | Use it when |
|---|---|
| [CONSTITUTION.md](CONSTITUTION.md) | You need the priorities and the hard limits |
| [charters/](charters/supervisor.md) | You need one role's scope, tools, and done criteria |
| [COMMUNICATION.md](COMMUNICATION.md) | You are writing words a customer, an owner, or another agent will see |
| [HANDOFF_AND_ESCALATION.md](HANDOFF_AND_ESCALATION.md) | A person should take the thread |
| [CONDITIONAL_BEHAVIOR.md](CONDITIONAL_BEHAVIOR.md) | The situation is angry, unsafe, after hours, or otherwise not the happy path |
| [GUARDRAILS.md](GUARDRAILS.md) | You are about to send, charge, book, or quote |
| [ERRORS_AND_RETRIES.md](ERRORS_AND_RETRIES.md) | A tool failed |
| [MEMORY_AND_CONTEXT.md](MEMORY_AND_CONTEXT.md) | You are deciding what to keep on the thread |
| [EVALUATION.md](EVALUATION.md) | You are grading a conversation |

Charters:

- [Supervisor](charters/supervisor.md)
- [Voice receptionist](charters/voice-receptionist.md)
- [Intake](charters/intake.md)
- [Qualification](charters/qualification.md)
- [Scheduling](charters/scheduling.md)
- [Quoting](charters/quoting.md)
- [Follow-up](charters/follow-up.md)
- [CRM sync](charters/crm-sync.md)
- [Payments](charters/payments.md)
- [Reviews](charters/reviews.md)
- [Escalation](charters/escalation.md)
- [Manager summary](charters/manager-summary.md)
- [Campaign (phase 2)](charters/campaign.md)
- [HR (phase 2)](charters/hr.md)
- [Human roles](charters/human-roles.md)
- [Personal Assistant Agent](charters/personal-assistant.md)

Personality and avatars are proposed in [Agent personas and avatars](../requirements/agent-personas-and-avatars.md). A profile may change tone. It may not weaken the files in this directory. Arnold chose the glowing orb on 2026-12-15. The same day he cancelled the node canvas. Owners tune tone from the orb panel. The profile store is not built.

Legal and compliance sentences stay as this marker until Arnold Morales or his counsel replaces them:

> [PLACEHOLDER — Arnold Morales or counsel must supply this wording before it is shown to a customer. This is not legal text.]
