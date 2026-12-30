# Agent instructions for this repository

Read this file first. It is the short source of truth: where the project stands, what is next, and how to work. Go to [ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md) only for the section you are changing.

## Where we are (update when a milestone merges)

- **Stage:** late implementation, early validation. The build is wide and tested. Almost no outside service has been proven live. The goal now is to prove the core slice, not to add breadth.
- **Core slice:** sign in, import contacts, chat, form to lead, invoice with pay link, email.
- **Built and merged:** assistant chat and voice (several jobs per request, `email_me`, revenue goal), Sales and Customers CRM, import wizard with undo, invoicing and Stripe pay link, phone receptionist, Home cards, lead forms, email campaigns, guided tour, get-started intake form with platform-admin review, instant self-signup, per-company pilot caps, plan tiers and feature flags, owner automation schedules, department channels with teammate SMS fallback, platform-admin observability dashboard, self-serve Phone and SMS number provisioning and the hosted SMS opt-in page, public pricing page, self-serve Stripe subscription checkout, billing portal, and subscription lifecycle webhooks, Pro (`tier_3`) hard usage caps and monthly voice-minute metering.
- **In this change (not merged):** workflow `cash_inventory_compliance` (W8: 13-week cash forecast with seasonality, plan revenue, payroll and bills, shortfall alerts that never move money, forecast accuracy tracking, job costing and a busy-but-not-profitable report, reorder suggestions and purchase-order drafts, vendor price-spike proposals, substitutions, stock variance review, warranty return deadlines, duplicate-bill holds, vendor bank-change verification, credential expiry alerts at 90/60/30 days, assignment blocking, permit and inspection holds; 9 approval gates, two owner-only; 56 scenarios in `tests/scenarios/cash_inventory_compliance/`). W1 to W7 are merged. After this come the chained end-to-end scenarios and the audit. See `docs/architecture/ARCHITECTURE.md`.
- **Merged:** a PR-size guide (`docs/skills/pr-size.md`) with a CI warning (`scripts/pr_size_check.py`). The Sales Agent as an instance of the Personal Assistant with a save-tool allowlist. Human approvals: a quote of $500 or more waits in Approvals for a person; anyone may answer what their role covers; items wait 30 days; "Always allow" rules (capped at $5,000 for money). See `docs/agents/human-approval.md`.
- **Merged earlier:** a virus check (ClamAV) on chat files. Staging and production refuse chat files until a ClamAV service is added in Railway (see `docs/runbooks/clamav-scanner.md`).
- **Tested with simulated outside calls only:** Stripe, SignalWire (replaced Twilio), QuickBooks, Salesforce, Jobber, Plaid, Meta, HubSpot, APNs, email (SMTP).
- **Migration head:** `0078_workflow_engine_runs`. `tests/test_agent_chat_history.py` asserts the head, so update it with any new migration.
- **Next, in order:**
  1. Go-live smoke test on staging (Arnold sets the company and owner variables, takes a backup, runs one deploy with `PURGE_DEMO_ON_START=1`, then unsets it).
  2. Email live with Resend (verified domain, `EMAIL_*` and `PUBLIC_BASE_URL` in Railway).
  3. Measure model cost per chat turn, then trim prompts with evidence.
  4. Stripe in test mode, then SignalWire (replaces Twilio).
  5. Turn on product billing in Stripe test mode: set `STRIPE_PRICE_TIER_1`, `STRIPE_PRICE_TIER_2`, and `STRIPE_PRICE_TIER_3`, activate the billing portal, and send the subscription webhook events. Checkout and lifecycle handling are in the app. This stays separate from the invoice pay links companies send their own customers.
- **Not built:** Face ID, in-app account deletion, App Store assets, funnels, courses, refunds from the desk, OCR, sales tax, payroll, Android, a two-way Slack or Teams bridge for team channels.

## Product model

- This is SaaS: one shared codebase that we host, one monthly fee per company. Multi-tenant stays the default.
- Customize with data first (per-company settings in `tenants.config`, flags), plugins only if needed, never a fork per customer.
- Every company can export its data. A dedicated deployment of the same code is a possible premium tier, built only when a customer pays for it. Selling the source is a special deal, not part of the product.

## Rules of work

- One feature per request. Write acceptance criteria first, build the smallest vertical slice, then test it.
- One outside integration at a time, in test mode first.
- Do not merge and do not deploy unless Arnold says so in that conversation. Railway deploys `main` to staging by itself after a merge.
- Never ask for secrets in chat. Keys go in Railway variables only.
- Seed data and examples use fictional people and companies.
- Legal and compliance sentences (consent, recording, quiet hours, fees, deletion, email footer) stay marked placeholders for Arnold or his counsel.
- Keep the architecture current in the same change: `docs/architecture/ARCHITECTURE.md`, its C4 diagrams, any ADR the change overturns, and `MERMAID.md` (generate it with [MERMAID_ARCHITECTURE_PROMPT.md](MERMAID_ARCHITECTURE_PROMPT.md); do not invent execution paths). Update `README.md` when a feature changes.
- Anything a user can see follows [UX_STANDARDS.md](docs/UX_STANDARDS.md): one obvious next step, plain words, about five choices up front, loading/empty/error states, works at 390 px, accessible.
- Repeated jobs have a short how-to card in [docs/skills/](docs/skills/README.md): shipping a feature, PR size (one or two features), migrations, public webhooks, outbound messages, UX review, frontend testing, the local test environment, phone script changes. Read the card before starting that kind of work.
- Agents in the product follow `docs/agents/`. Those files govern runtime behavior. This file governs work in the repository.

## Checks before a pull request

- Python: `ruff check packages apps tests`, `ruff format --check .`, `pytest` (needs Postgres with pgvector; fresh database for a full run).
- Desk (`apps/admin-web`): `npm run lint` (Biome), `npm run typecheck`, `npm test`.
- CI runs the same checks plus an API image build. Wait for all of them to pass.

## Pull request and merge

1. Branch from the latest `main`. Commit with the `Co-Authored-By` trailer your session gives you.
2. Open the pull request, wait for CI to pass, tell Arnold what changed and what was not verified.
3. Merge (merge commit) only after Arnold says so.

## Decisions to remember

- Modular monolith, one shared Postgres with row-level security per company (ADR 0001, 0002). The company comes from the signed-in session, never from the request body (ADR 0005).
- Outside services sit behind ports with mock adapters (ADR 0003). Real adapters are added one at a time.
- Money figures are hidden from roles that should not see them. Only the owner sees revenue, campaigns and forms.
- Chat saves only what the owner asks for, writes each save to the action ledger, and never changes prices, refunds or contracts. Email to anyone but the owner waits for a confirm card.
- The look is Apple-style: gray and white or black pages, one blue accent, system font. Panels, cards and bubbles are glass over a soft color glow (see ARCHITECTURE, Look and feel). Change the CSS variables in `globals.css`, not individual components. Filled controls are `bg-accent text-white`.
- Replies are casually professional and never use divider lines between paragraphs.
