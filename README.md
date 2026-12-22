# North Crest AI Business OS

Multi-tenant desk for home-services companies (HVAC, plumbing, electrical, and similar). Agents run the customer journey from first lead to paid invoice. Postgres is the system of record. People approve anything risky.

Nothing here is deployed by the repo. Railway deploys `main` to staging; production is a separate step Arnold decides.

## Contents

1. [What it is](#what-it-is)
2. [Features](#features)
3. [Specs](#specs)
4. [Environment variables](#environment-variables)
5. [Limits and defaults](#limits-and-defaults)
6. [Live vs. mocked](#live-vs-mocked)
7. [Not built yet](#not-built-yet)
8. [Run locally](#run-locally)
9. [Checks](#checks)
10. [Design](#design)

## What it is

A web desk (and an iPhone shell) for the owner and office staff of a service company. Think of it as a front office that never sleeps: AI agents answer, qualify, book, quote, invoice, and chase payment; the humans see everything in one place and approve what matters.

## Features

### Agents and assistant
- **Agents hub**: Receptionist, Personal Assistant, and Sales agents shown as orbs with a tone panel and status strip. No node graph (the `/workflows` canvas is deprecated).
- **Personal Assistant Agent**: chat on every desk page and at `/assistant` for owner and dispatcher. Reads fleet counts, drafts and sends email (SMTP), speaks replies (ElevenLabs, or browser speech), listens (browser speech recognition), optional auto-activate on app open. Mock mode with no model key.
- **Several jobs in one request**: say "add Val, book her tomorrow at 1, make a task, email me my week, and what is revenue this month?" and the assistant does each one, then gives a short recap. It can email the owner's own address straight away (`email_me`, no confirm card), look up the coming schedule (`upcoming_schedule`), report revenue against the monthly goal (`revenue_snapshot`), and save the goal (`set_revenue_goal`). Email for anyone else still waits for a confirm card.
- **Reply style**: replies are casually professional and never use divider lines between paragraphs (dashes inside sentences are fine). Lead, task, and meeting saves run when asked, even if the same message also asks for a refused action. A draft invoice waits for Yes, No, or Other after the requested reads. The faint steps log sits on the right of the reply and shows structured labels only.
- **Flows F1–F23**: lead capture, speed-to-lead, inbound calls, qualification and scoring, booking, reminders and no-show, quotes, deposits, dispatch, job completion and invoice, collections, reviews, upsell and recall, referrals, marketing, finance back office, HR, tenant onboarding, consent and quiet hours, data deletion/export, owner digest, human escalation, error and dead-letter handling. F1–F14, F19, F22, F23 are first-slice. See [ARCHITECTURE.md §8.4](docs/architecture/ARCHITECTURE.md).
- **Command Center, Inbox, Approvals**: one inbox for calls, texts, and email; an approvals queue for anything an agent should not do alone; escalation hand-off stops agents from speaking.

### Home, marketing and tour
- **Home cards**: revenue this month against a monthly goal (owner sets it on the card or by asking the assistant), what is coming up this week, and a live feed of new leads with where each came from. Dispatchers see leads and the calendar but not money.
- **Forms** (`/marketing`): create a public lead form, copy the link or an iframe embed. Each answer becomes a lead in Sales tagged with the form's source; a hidden spam field and a daily cap protect it; an optional "send me news and offers" box adds the person to the email list.
- **Email campaigns** (`/marketing`): add people who agreed to hear from you (the owner ticks that they did), write a campaign, send yourself a test, then send in batches of 100. Every email carries the company name, the mailing address, and a one-click unsubscribe; a campaign test uses a real unsubscribe token for the owner's address. Sending stays off until a mailing address is saved and email is set up. Someone who unsubscribes stays off the list. Legal wording stays a marked placeholder for review.
- **Model use** (Insights page, owner only): measured tokens in and out per chat turn, and model calls per turn, for the last 7 days.
- **Download my data** (Settings, owner only): one ZIP of CSV files with contacts, leads, quotes, jobs, invoices, payments and more. Passwords, tokens and deleted records are left out, and each download is written to the action ledger.
- **Profile photo** (Settings): each signed-in person can upload, replace, or remove their own JPEG, PNG, or WebP (5 MB). It shows in the account menu and next to teammates, with initials when none is set. This is not a company logo. The file is stored in Postgres, so a restart does not drop it.
- **Create account** (public `/signup`, linked from sign-in and get-started): a new company enters its name, the owner's name, email, and password. The account is created at once, the owner is signed in, and they land in their own workspace. Signup is rate limited.
- **Pilot caps**: each company is capped at 100,000 AI tokens a day, 1,000,000 a month, 100 outbound emails a month, and 50 outbound texts a month. Voice minutes stay uncapped unless `PILOT_MONTHLY_VOICE_MINUTE_LIMIT` is set. Hitting a cap returns a plain 429. Password-reset mail is not counted. The platform admin can override one company's caps at Quotas without a redeploy. Empty override uses the default. Zero means no cap for that company.
- **Plans and feature flags**: a new signup starts on `pilot`. Paid tiers are `tier_1`, `tier_2`, and `tier_3`. Each tier turns desk modules on or off and sets default caps. Tier 1 is 200 texts, 500 emails, 3 million AI tokens a month (250 thousand a day), and 100 voice minutes. Tier 2 is 500 texts, 2,000 emails, 8 million tokens (500 thousand a day), and 400 voice minutes. Tier 3 is 1,500 texts, 5,000 emails, 20 million tokens (1 million a day), and 1,000 voice minutes. A per-company override wins. The desk hides modules the plan does not include, and the API returns 403 if those routes are called directly. Stripe subscription webhooks can move a company between tiers when the price ids are set. The platform admin can change any company's plan and flags at Quotas.
- **Observability** (`/observability`, platform admin): deploy health, signup counts by tier, usage against caps, SMS and reminder totals, and filterable error and worker logs. The page refreshes every 30 seconds while the tab is open and pauses when the tab is hidden. Logs older than the retention window (default 21 days) are pruned.
- **Get started** (public `/get-started`, linked from sign-in): a new company can still tell us its name, contact, industry, team size, what it wants help with and what it uses today. It is saved as an application, spam-limited, and reviewed by the platform admin at Applications. The page also links to instant create-account.
- **Pricing** (public `/pricing`, no sign-in): Starter $129, Growth $249, Pro $449, and Enterprise from $899 a month. Unlimited seats, month to month on those published prices, one-click data export, and one legal entity with one A2P 10DLC brand per company. Create account opens `/signup`. Enterprise and “set it up for me” open `/get-started`. The page does not take a card. A new account still starts on the pilot plan until a paid tier is set.
- **Feedback** (`/feedback`, sidebar): any signed-in person can send “Tell us what you think.” with an optional score and category. The owner sees notes from the company. Submissions are rate limited. When alert email is set, we get a copy; mail failure never drops the note.
- **Guided tour**: a "Take a quick tour" button on Home walks through the places each role can open.

### Sales and leads
- **Sales CRM** (`/sales`): leads and companies on one screen, a pipeline tab with five stages, and a calendar of the same technician visits Dispatch shows; lead scoring (0–100, tiers A/B).
- **Customers CRM** (`/customers`): imported contacts, plus people you have done business with (a won lead, a sent invoice, or a job), with jobs, invoiced, balance owed, and last activity. Search by name, email, or phone. The assistant customer count uses this same list.
- **Lead intake**: signed webhook `POST /v1/webhooks/leads` (per-source key shown once, stored hashed, rotate or switch off); **Meta lead ads** (`GET/POST /v1/webhooks/meta`, verify token, signature check, Graph fetch); dedupe by external id or fingerprint; every arrival logged. Configure at Settings → Lead intake.
- **Texting**: consent never assumed (needs "agreed" plus the consent wording); STOP wins when latest, START re-grants; quiet hours (default 20:00–08:00 tenant time); two automations, off by default; SignalWire adapter with signature check; HELP reply only from owner-typed text. Settings → Phone & SMS.
- **Phone & SMS** (`/settings/phone-sms`): get a local number (A2P 10DLC) or a toll-free number, pick from available inventory, save the legal business profile (EIN sealed with `CONNECTOR_SECRET`, last four shown), and submit carrier registration. A public `/sms-policy/[slug]` page is created for the hosted opt-in and privacy wording. Existing manual sending-number entry stays on the Texting tab. Paid SignalWire purchases stay off unless `SIGNALWIRE_LIVE_PROVISIONING=1`.
- **Automation schedule and reminders** (Settings): the owner sets the company time zone, morning and evening briefing hours, appointment reminder offsets (default 24 hours and 2 hours), and the send window for automatic customer texts (default 9:00 AM–7:00 PM local). The worker sends due reminders with no model call, never twice for the same visit and offset, and never past the monthly SMS cap. The owner can also change the same rules in chat.
- **Import wizard** at `/import`, three steps: pick the source, drop files or paste, check and import. Reads xlsx (multi-sheet), csv/tsv/semicolon/pipe; guesses columns; maps CRM stage words to the five stages; shows a dry run; commits; **undo for 7 days**. Imports never grant text consent.
- **CRM connections**: one-click connect for HubSpot, Salesforce, and Jobber (OAuth, tokens sealed with `CONNECTOR_SECRET`); each pull becomes a CSV that goes through the same wizard checks, dry run, and undo.
- **Setup checklist** (Settings → Setup): "Connect your accounts", with a Books and bank panel, shows which env var names are set or missing (never values) and the webhook URLs to paste into SignalWire, Meta, HubSpot, and Apple.

### Phone receptionist
- **Automated receptionist on SignalWire Voice** (Settings → Phone receptionist): answers the company's number, says it is automated, asks what the caller needs and their name, and saves a lead for the calling number. During open hours, saying "representative" connects a live person; a gas, smoke, or flood word connects at any hour and marks the lead URGENT. After hours it only takes a message. Two silent turns end the call politely. Spoken prompts use ElevenLabs Hailey when `ELEVENLABS_API_KEY`, `PUBLIC_BASE_URL`, and `SIGNALWIRE_SIGNING_KEY` are set, and SignalWire's built-in voice when they are not. Calls are never recorded. A call log shows each call's outcome.
- Fixed script, not a language model, so it cannot promise prices or invent answers.
- It is not a desk chat. There is no Voice Receptionist orb. Owners configure it in Settings.
- A conversation core (call states, slots, code guards, the four receptionist tools, and shared transfer control) lives in `packages/sales/northcrest_sales/receptionist/`. Live calls still use the Gather script. Booking stays off by default. The hold line is announced before a transfer dial. An unanswered transfer that cannot save a message is recorded as needing follow-up. An emergency speaks the safety line alone, then uses the same transfer path without the hold line. If that transfer is unanswered and the message does not save, the caller is told to call back once they are safe. Model-requested tools stay blocked for the rest of the call. The core is covered by `tests/test_receptionist_core.py`, `tests/test_receptionist_transfer.py`, and `tests/test_receptionist_transfer_outcome.py` and does not open a network socket.
- The receptionist text model is `RECEPTIONIST_MODEL`, not `ASSISTANT_MODEL`. The default is `gpt-5.6-luna`. An unknown name fails and is not mapped to another model. Compare models with the matching key set: `python3 -m northcrest_sales.receptionist.benchmark --models gpt-5.6-luna,claude-haiku-5-5,claude-sonnet-5-5 --repeat 8 --min-model-turns 100 --rpm 60`. OpenAI models need `OPENAI_API_KEY`. Claude models need `ANTHROPIC_API_KEY`. Without a key, verify the harness with `python3 -m northcrest_sales.receptionist.benchmark --fake`.
- Code answers hours, a configured visit fee, and a service-area check from company settings. A missing setting is unknown, and a price quote beyond the visit fee goes to a person.
- Before a receptionist tool runs, code checks the current state, the collected slots, caller confirmation, and the times offered on that call. A valid transfer is never blocked. Booking stays off by default. After a successful booking the call closes, and that same visit is not offered again. A change to a booked visit is taken as a message.
- On each conversation-core turn, code checks the caller's ZIP against that company's service area. Once the area and trade are known, it offers read-only availability unless the caller refused or asked only for a callback, quote, or person. Booking arguments are filled from the session after a contradiction check. Luna returns one strict JSON object on the same model call: the person label, then the spoken reply, then caller facts with exact quotes. Code speaks only the decoded spoken field and accepts a fact only with a matching quote. An unknown ZIP stays unknown. Live Gather calls are unchanged.
- On the conversation-core path, the same model call returns the person label as the first fields of one strict JSON object. `none` means no person is needed. The label is never spoken. Code ignores a needed-person label on an ordinary visit, fee, or callback turn. An in-memory sentence match can also flag a needed person. The stored limits are threshold 0.50, margin 0.04, and strong margin 0.30, tested on `text-embedding-3-small`. `build_live_person_matcher` is not connected to live calls. Compare the four arms with `python3 -m northcrest_sales.receptionist.person_benchmark`. A live run needs `OPENAI_API_KEY`. Without a key the command stops and does not invent results.
- A SignalWire live transfer adapter can dial the company's saved transfer number, play a code-built summary, and bridge only after the human presses 1. It is off unless `RECEPTIONIST_LIVE_TRANSFER=1`. Live Gather calls stay on the existing script.
- Deepgram Flux speech-to-text sits behind `SttPort` in `packages/adapters/northcrest_adapters/deepgram_flux.py`. It is not on live calls. The key is `DEEPGRAM_API_KEY`. Every connection sends `mip_opt_out=true`. An opt-in live check is `DEEPGRAM_LIVE_CHECK=1 python3 scripts/deepgram_flux_live_check.py clip.wav` with an 8 kHz mu-law WAV. CI does not run that check.

### Operations
- **Dispatch calendar**: day, week, month. Technician jobs from scheduled visits, owner and dispatcher meetings and quarterly goals, per-company tab order and default tab.
- **Email dashboard** (`/mail`, owner and dispatcher): one inbox across accounts with five dashboard cards, a since-your-last-visit summary, search and filters, priority with a written reason (your choice always wins), needs-reply and follow-up tracking, owners, internal notes and history, categories, quick replies, suggested tasks you confirm, snooze, and response analytics with a date range and the conversations behind every number. It runs on sample mail until a real mailbox is connected (mail sync is not built yet), and replies are saved but not emailed.
- **Jobs and field view**: technicians see only their assigned jobs.
- **Vendors**, **Reviews** (private rating first, public link for 4–5), **Fleets**, **Engineers/Teammates** (invite by email, single-use link, 7 days). Creating an invite shows the join link on the Team screen and emails it when SMTP is set.
- **Department channels** on Teammates (`#sales`, `#dispatch`, `#field`, `#billing`, plus channels an owner adds). A customer or job card has the same internal thread. `@mentions` match a teammate's name, email handle, role, or department. A teammate with text fallback on gets a short SMS through SignalWire and can reply into that thread. Quiet hours and the monthly SMS cap still apply. A Slack or Teams bridge is not in this build.
- **Onboarding** for new companies; **Insights** dashboards; **Governance** modules.

### Money
- **Invoicing**: quote to invoice, deposit credit, tax from tenant config, payments and dunning flow.
- **Card payments (Stripe)**: an invoice sent with Online payment gets a private pay link. Each visit reuses the open Stripe Checkout page for what is still owed. A changed balance or an expired session is expired at Stripe before a new page is offered. The create call reuses a stable Idempotency-Key, so a timeout retry does not open a second session. If Stripe is not set up, the pay page still shows the company, invoice and amount, and says online payment is not turned on. A signed Stripe webhook records the card payment once and lowers the balance. A crash before the event is marked done leaves it retryable. No card data touches this app.
- **QuickBooks**: sends sent invoices and their payments to QuickBooks Online, 25 at a time, never twice. Nothing in QuickBooks is edited or deleted.
- **Bank feed (Plaid)**: sign in to your bank on Plaid's page; settled transactions flow through the same matching as a pasted statement. Matches are evidence only and never mark an invoice paid.
- **Finance**: insights, expenses, budgets, profit; bank statement import and matching; early-pay discounts; tax prep. Calculations are client-side pure TypeScript; the backend persists and enforces.

### Mobile
- **Floating bottom nav** on phones (Home, Inbox, Sales, Calendar, More).
- **iPhone app shell** (`apps/mobile`, Capacitor 7): loads the deployed web app, safe-area aware, microphone permission text. **Push notifications** via Apple (APNs): owners and dispatchers are pinged for new leads and inbound texts, with no private details in the push. Settings → Phone notifications, with a test button.

### Safety and trust
- Multi-tenant with row-level security; roles enforced on every route.
- Webhooks signed; replay window enforced; logs redacted; phone numbers masked.
- Consent, quiet hours, and do-not-contact checked before any outbound message.
- Legal and compliance wording is marked placeholder until counsel supplies it.

## Specs

**Stack**
- Frontend: Next.js 15, React 19, TypeScript 5.8, Tailwind 3, Biome, Vitest.
- Backend: Python, FastAPI, LangGraph 1.0 for agent flows, Alembic migrations, pytest, Ruff.
- Database: Postgres 16 with pgvector; RLS via `app_tenant()`.
- Mobile: Capacitor 7 (iOS).
- Hosting: Railway (staging). Docker images for API, worker, voice gateway, brain, agents.

**Repo layout**
| Path | Purpose |
|---|---|
| `apps/admin-web` | Next.js desk |
| `apps/api` | FastAPI HTTP API (`/v1/*`) |
| `apps/brain` | Agent runtime |
| `apps/voice-gateway` | Phone/voice handling |
| `apps/worker` | Background jobs, outbox |
| `apps/mobile` | Capacitor iOS shell |
| `packages/*` | Domain code: `adapters`, `agents`, `assistant`, `contracts`, `core-domain`, `db`, `dispatch`, `governance`, `harness`, `imports`, `invoicing`, `observability`, `onboarding`, `ports`, `sales`, `spend`, `team`, `tenancy`, `verticals`, `workflows` |
| `alembic/versions` | migrations, head `0071_receptionist_call_transfers` |
| `docs/` | Architecture, ADRs, agent playbooks, plans |

**Architecture**: ports and adapters. Every outside service (SMS, email, calendar, payments, push, models, voice) is a port with a mock and a real adapter, so the app runs end to end with no accounts.

**Multi-tenancy**: every table carries a tenant id and an RLS policy. DB roles: `northcrest_app`, `northcrest_worker`, `northcrest_platform`. Tenant comes from the signed session, never the request body.

**Roles**
| Role | Can |
|---|---|
| owner | everything, incl. settings, connections, money, team |
| admin | leads and schedule; no money records or team changes |
| dispatcher | sales, import, texting, calendar, assistant |
| technician | own assigned jobs only |
| platform admin | create tenants; no inbox browsing |

**API route families** (`/v1/...`): auth, team, assistant, agents, sales (contacts, leads, pipeline), dispatch and meetings, invoices and finance, `subscription` (checkout and billing portal for Starter, Growth, and Pro), `feedback`, `admin/observability`, `webhooks/leads`, `webhooks/meta`, `webhooks/signalwire` (sms, status, voice), `webhooks/stripe`, `pay/{token}`, `voice/*`, `bank-feed/*`, `imports/*` (detect, preview, dry-run, commit, history, undo), `connections/*`, `setup/status`, `devices/*`, `texting/*`, `settings/texting/onboarding`, `sms-policy/{slug}`, `automation/settings`. `/docs` is off unless `ENABLE_API_DOCS` is true on a local or dev environment.

**Security**: hashed passwords, httpOnly session cookies (`Secure` in production or on HTTPS), login, password-reset, signup, and desk feedback rate limits (login also caps failures per email when the client IP rotates), a forgot-password flow that does not reveal whether the email exists, staff desk proxy allows only `/health` and `/v1/*` under `/api/backend`, public `/v1/f`, `/v1/pay`, `/v1/unsubscribe`, `/v1/webhooks`, `/v1/sms-policy`, mail OAuth callback paths (`/v1/mail/gmail/callback`, `/v1/mail/outlook/callback`), connector OAuth callback paths (`/v1/connections/hubspot/callback`, `/v1/connections/salesforce/callback`, `/v1/connections/jobber/callback`, `/v1/connections/quickbooks/callback`), and `/v1/bank-feed/callback` are forwarded to the API with signature headers kept, secrets only in environment variables, connector tokens encrypted at rest, OAuth state HMAC-signed with a 10-minute life.

**Tests (last full run)**: 976 pytest, 456 Vitest. CI runs image build, Vitest, and pytest with Postgres.

## Environment variables

Set these as Railway variables (or in a local `.env`). Never paste keys into chat or the app. See `.env.example` for local defaults.

| Area | Variables |
|---|---|
| Core | `DATABASE_URL`, `DATABASE_URL_WORKER`, `DATABASE_URL_PLATFORM`, `SESSION_SECRET`, `NORTHCREST_ENV`, `ENABLE_API_DOCS` |
| Observability | `OBSERVABILITY_RETENTION_DAYS` (default 21, clamped to 14–30). Optional `RAILWAY_API_TOKEN` plus Railway project, service, and environment ids for deploy status |
| Seed logins (local) | `DEMO_PASSWORD`, `PLATFORM_ADMIN_PASSWORD` |
| Assistant | `OPENAI_API_KEY`, `ASSISTANT_MODEL` |
| Phone receptionist model (not live yet) | `RECEPTIONIST_MODEL` (separate from `ASSISTANT_MODEL`; unknown names fail) |
| Phone receptionist speech-to-text (not live yet) | `DEEPGRAM_API_KEY` (missing key fails only when the adapter is built) |
| Phone receptionist live transfer (not live yet) | `RECEPTIONIST_LIVE_TRANSFER` (set to `1` only to turn on conversation-core transfer webhooks) |
| Voice | `ELEVENLABS_API_KEY`, `ELEVENLABS_MODEL_ID`, `ELEVENLABS_VOICE_ID` (desk replies and the phone receptionist; Hailey by default) |
| Email | `EMAIL_SMTP_HOST`, `EMAIL_FROM`, `EMAIL_SMTP_PORT`, `EMAIL_SMTP_USER`, `EMAIL_SMTP_PASSWORD`; `APPLICATION_ALERT_EMAIL` (who is emailed when someone applies or sends desk feedback) |
| Texting and phone (SignalWire) | `SIGNALWIRE_PROJECT_ID`, `SIGNALWIRE_API_TOKEN`, `SIGNALWIRE_SPACE`, `SIGNALWIRE_SIGNING_KEY`, `PUBLIC_BASE_URL`, `SIGNALWIRE_LIVE_PROVISIONING` (set to `1` only to buy real numbers) |
| Card payments | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` |
| Product plans | `STRIPE_PRICE_TIER_1`, `STRIPE_PRICE_TIER_2`, `STRIPE_PRICE_TIER_3`, `PILOT_FINANCE` |
| Meta lead ads | Meta app id/secret, verify token and page token (see Settings → Setup for exact names) |
| Gmail (Email screen) | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `CONNECTOR_SECRET`, `PUBLIC_BASE_URL` |
| Outlook (Email screen) | `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `CONNECTOR_SECRET`, `PUBLIC_BASE_URL` |
| Meta ads results (Marketing) | `META_APP_ID`, `META_APP_SECRET`, `CONNECTOR_SECRET`, `PUBLIC_BASE_URL` |
| HubSpot | `HUBSPOT_CLIENT_ID`, `HUBSPOT_CLIENT_SECRET`, `WEB_BASE_URL`, `PUBLIC_BASE_URL` (redirect is `/v1/connections/hubspot/callback`) |
| Connections | `CONNECTOR_SECRET` (encrypts stored tokens) |
| Salesforce, Jobber | `SALESFORCE_CLIENT_ID`, `SALESFORCE_CLIENT_SECRET`, `JOBBER_CLIENT_ID`, `JOBBER_CLIENT_SECRET`, `PUBLIC_BASE_URL` (redirects `/v1/connections/salesforce/callback` and `/v1/connections/jobber/callback`) |
| QuickBooks | `QUICKBOOKS_CLIENT_ID`, `QUICKBOOKS_CLIENT_SECRET`, `QUICKBOOKS_ENV` (`sandbox` while testing), `PUBLIC_BASE_URL` (redirect is `/v1/connections/quickbooks/callback`) |
| Bank feed | `PLAID_CLIENT_ID`, `PLAID_SECRET`, `PLAID_ENV` (`sandbox` or `production`), `PUBLIC_BASE_URL` (redirect is `/v1/bank-feed/callback`) |
| Push (Apple) | `APNS_KEY_ID`, `APNS_TEAM_ID`, `APNS_BUNDLE_ID`, `APNS_KEY_P8`, `APNS_ENV` (`sandbox` for Xcode builds) |
| iPhone shell | `CAP_SERVER_URL` (URL the app loads) |

## Limits and defaults

- Import: 10 MB per file, 5,000 rows, undo within 7 days (soft delete).
- Quiet hours for texting: 20:00–08:00 in the company's timezone.
- Team invite link: single use, expires in 7 days.
- Lead tiers: A at 70, B at 40 (tenant configurable).
- Quote link expiry: 14 days.
- Retry backoff on errors: 2 s, 8 s, 30 s, three tries, then dead-letter.
- Pilot caps per company: 100,000 AI tokens a day, 1,000,000 a month, 100 emails a month, 50 texts a month. `0` turns a cap off. Paid tiers raise those caps. Platform admin overrides live in Quotas.

## Live vs. mocked

| Piece | Without keys | With keys |
|---|---|---|
| Assistant model | Mock replies from fleet counts | OpenAI |
| Voice | Browser speech | ElevenLabs |
| Texting and calls | `MockSms` (recorded); calls need SignalWire | SignalWire |
| Card payments | Pay page says online payment is off | Stripe |
| QuickBooks, Salesforce, Jobber, bank feed | Setup checklist shows missing | Real connect |
| Push | `MockPush` | Apple APNs |
| Email | "Not set up" notice | SMTP |
| HubSpot / Meta | Setup checklist shows missing | Real connect |
| Payments, bank feed, calendar, telephony | Mock ports | Adapters can be added one at a time |

Real SignalWire (texts and calls), Stripe, Meta, HubSpot, Salesforce, Jobber, QuickBooks, Plaid, APNs, and Xcode builds have not been exercised from this repo's test environment. Each is tested with its outside calls simulated.

## Not built yet

Face ID unlock, in-app account deletion, App Store assets and privacy policy, a transactional email provider with open and click tracking (email goes over plain SMTP), funnels, digital products, courses, a community area, payroll, Housecall Pro and ServiceTitan connectors (file import works today), refunds from the desk, receipt OCR, sales tax engine, notification preferences by type, Android, a two-way Slack or Teams bridge for department channels.

Outside-account steps Arnold owns: SignalWire account, number (with voice on), and A2P 10DLC registration; Stripe account; QuickBooks, Salesforce, Jobber developer apps; Plaid account; Meta Business, Page, and app review; HubSpot developer app; Apple Developer account, APNs key, final app identifier, and a Mac with Xcode.

## Run locally

Postgres, the API, the worker, the voice gateway, the desk, and one container per agent:

```bash
docker compose up --build
```

Open http://localhost:3000. The sign-in fields start empty. The desk does not render a demo email or password, and it does not read `DEMO_PASSWORD`, `PLATFORM_ADMIN_PASSWORD`, or a `NEXT_PUBLIC_*` credential. For the local seed, type `jordan.hale@summitpeak.example` and the `DEMO_PASSWORD` from your environment (`.env.example` names the local default). The platform admin seed account is `admin@test.com`. Its password is `PLATFORM_ADMIN_PASSWORD`, which `.env.example` leaves empty. Those values stay on the server until you type them.

Dispatch is a day, week, and month calendar. Technician jobs come from scheduled visits. Owners and dispatchers add team meetings and quarterly goals. Settings chooses which of those tabs the company sees, in what order, and which opens first. Sign in as `riley.brooks@summitpeak.example` with the same `DEMO_PASSWORD` to see only Riley's jobs.

The node canvas at `/workflows` is deprecated as of 2026-12-15 and is not the product plan. It was too complex for owners. The route is still in the tree until a cleanup pass. Owners use the agent orbs, not a graph. See [Agent personas and avatars](docs/requirements/agent-personas-and-avatars.md).

The Personal Assistant Agent is on every desk page for the owner and the dispatcher, and at `/assistant`. Leave `OPENAI_API_KEY` empty to stay in mock mode. Replies then quote this tenant's fleet counts. Set `ASSISTANT_MODEL` (default `gpt-6-luna`) only on a host that holds the key. Spoken replies use ElevenLabs when `ELEVENLABS_API_KEY` is set on the API (`ELEVENLABS_MODEL_ID` defaults to `eleven_multilingual_v2`, `ELEVENLABS_VOICE_ID` defaults to Hailey). An empty key leaves voice unavailable and the desk uses the browser's speech synthesis. The key is not sent to the browser. Listen uses the browser's speech recognition. "Auto-activate assistant when the app opens" is off until that user turns it on in Settings. Email actions send over SMTP only when `EMAIL_SMTP_HOST` and `EMAIL_FROM` are set on the API (`EMAIL_SMTP_PORT` defaults to 587; `EMAIL_SMTP_USER` and `EMAIL_SMTP_PASSWORD` are optional). Without them the assistant says email is not set up. Do not deploy.

If you already have Postgres on the host with the roles in `.env.example`:

```bash
pip install -e '.[dev]'
./scripts/dev.sh
```

`scripts/dev.sh` migrates, seeds, and starts the API and the Next.js desk. The agent containers are the compose path.

The seed also fills the North Crest desk with fictional showcase data (leads, jobs, invoices, agent activity) so a fresh environment is not empty. It runs once per company and skips any company that already has contacts. See `packages/db/northcrest_db/showcase.py`.

To try the desk with seeded fictional data and no API or database:

```bash
cd apps/admin-web && npm install && NEXT_PUBLIC_DESK_ADAPTER=mock npm run dev
```

## Checks

```bash
ruff check packages apps tests
pytest
cd apps/admin-web && npm run typecheck && npm run lint && npm test
```

## Design

- [Agent personas and avatars](docs/requirements/agent-personas-and-avatars.md)
- [Architecture](docs/architecture/ARCHITECTURE.md)
- [Data model ADR](docs/adr/0013-postgres-system-of-record.md)
- [Budget VMs, AWS later](docs/adr/0011-budget-vms-aws-later.md)
- [Agent runtime](docs/adr/0012-agent-runtime-port.md)
- [Workflow nodes](docs/adr/0023-langgraph-workflow-nodes.md)
- [Deploy notes (do not run them yet)](infra/deploy/README.md)
- [Execution map](MERMAID.md)
