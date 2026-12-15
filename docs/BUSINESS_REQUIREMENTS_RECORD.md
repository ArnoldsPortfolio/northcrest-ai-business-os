# Business requirements record

Date: 2026-12-12

Recorded by: Arnold Morales confirmed the 2026-12-11 record and the adjustments below. Gaps he has not filled in (formal uptime SLA, metric targets, and legal wording) stay open on purpose. They are listed again in the architecture open questions.

1. Business goal
   Answer: "Business in a box" for home-services companies. AI agents run the full customer journey and the back office (flows F1–F23), sold by North Crest Ventures as multi-tenant SaaS.

2. Users and roles
   Answer: Callers and customers, the business owner, dispatcher and office staff, technicians, and a North Crest platform admin. Permissions follow the architecture. Anything beyond that is not recorded.

3. Core workflows
   Answer: Flows F1–F23. Lead capture through referral, plus marketing, finance, HR, tenant onboarding, consent and quiet hours, data deletion, owner reporting, human escalation, and error, retry, and dead-letter handling.

4. Must-have vs nice-to-have features
   Must-have: the 23 P0 features.
   Nice-to-have: 16 P1 features and 7 P2 features.
   First build, once this design is approved: a working polished core. P0, flows F1–F14 end to end, and the full staff UI. Cross-cutting gates those flows already call (consent, escalation, error handling) are part of that core. Phase-2 flows wait.

5. Integrations
   Answer: Telephony and SMS are mocked for v1. The telephony and SMS port is built so a Twilio or Telnyx adapter can be added later. A real vendor adapter is not part of v1. OpenAI Realtime via the OpenAI Agents SDK is behind a port and runs as a mock when no key is set. Calendar, Stripe, and email sit behind ports with working mocks for local development.

6. Data, privacy, and compliance
   Answer: The product stores customer personal data, call recordings and transcripts when recording is enabled, and payment references. It does not store raw card numbers. Consent, quiet hours, and deletion follow F19 and F20. Exact legal wording is not recorded. Arnold or his counsel will supply it. Until then the product uses marked placeholders and does not present those placeholders to customers as policy.

7. Scale and volume
   Answer: v1 must support 100 or more tenants. The data layer, indexes, queues and background work, rate limits, and per-tenant configuration are designed for that load. A formal growth target past v1 is not recorded.

8. Availability and uptime
   Answer: 24/7 phone answering is expected. A formal uptime SLA is not recorded.

9. Budget and hosting constraints
   Answer: About $100–$300 per month to run. Hosting targets are Vercel for the frontend, Railway for the backend, and Neon Postgres. Configuration only. This design does not deploy anything.

10. Timeline
    Answer: v1 usable in about two weeks after the design is approved. Priority is a working, polished core: P0 features, flows F1–F14 end to end, and the full UI.

11. Success metrics
    Answer: Calls answered, missed-call rate, speed-to-lead, jobs booked, quotes sent and accepted, deposits and invoices collected, and response time. Numeric targets are not recorded.

12. Who maintains it
    Answer: Arnold Morales, with AI coding agents.

Coding rules from Arnold (2026-12-11): object-oriented design throughout; idiomatic Python and idiomatic TypeScript; every function follows the Single Responsibility Principle. Also: high modularity, very low coupling, explicit ports, about two levels of nesting with guard clauses, tenant id from the authenticated session only, and no secrets in the repo.

Later proposals are not part of this confirmed record. See [Agent personas and avatars](requirements/agent-personas-and-avatars.md).

On 2026-12-15 Arnold cancelled the node canvas. It was too complex for owners. Flows F1–F23 are not edited as a graph. The agent orbs are the main agent UI. A status strip and a short activity feed replace the canvas. The code is still in the tree until a cleanup pass.
