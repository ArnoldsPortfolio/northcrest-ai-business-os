# Repository execution map

Generated from the files in this branch. F1–F23 are compiled in `packages/agents/northcrest_agents/catalog.py` and run by `supervisor.py`. The desk writes one activity row and one metric sample per hop.

## Static dependencies

```mermaid
flowchart LR
  web["apps/admin-web"] --> api["apps/api/northcrest_api/main.py"]
  api --> brain["packages/agents/northcrest_agents/lead_graph.py"]
  api --> assistant["packages/assistant/northcrest_assistant/service.py"]
  api --> dispatch["packages/dispatch/northcrest_dispatch/service.py"]
  api --> gov["packages/governance/northcrest_governance/service.py"]
  api --> wf["packages/workflows/northcrest_workflows"]
  api --> sales["packages/sales/northcrest_sales"]
  api --> team["packages/team/northcrest_team"]
  team --> pg
  wf --> team
  dispatch --> team
  assistant --> team
  wf --> pg
  assistant --> gov
  api --> repos["packages/db/northcrest_db/repositories.py"]
  dispatch --> store["packages/db/northcrest_db/dispatch_store.py"]
  store --> pg[("Postgres")]
  api --> tenancy["packages/tenancy/northcrest_tenancy/binding.py"]
  repos --> pg[("Postgres")]
  alembic["alembic/versions/0001_initial.sql"] --> pg
  alembic3["alembic/versions/0003_main_assistant.py"] --> pg
  alembic4["alembic/versions/0004_listen_preference.py"] --> pg
  alembic5["alembic/versions/0005_dispatch_calendar.py"] --> pg
  alembic6["alembic/versions/0006_governance.py"] --> pg
  alembic9["alembic/versions/0009_workflow_engine.py"] --> pg
  alembic15["alembic/versions/0015_personal_assistant_agent.py"] --> pg
  alembic16["alembic/versions/0016_sales_stage.py"] --> pg
  alembic17["alembic/versions/0017_client_onboarding.py"] --> pg
  alembic18["alembic/versions/0018_import_batches.py"] --> pg
  alembic19["alembic/versions/0019_marketing_spend.py"] --> pg
  alembic20["alembic/versions/0020_team_access.py"] --> pg
  agents["packages/agents"] --> ports["packages/ports/northcrest_ports/protocols.py"]
  agents --> gov
  assistant --> aport["packages/assistant/northcrest_assistant/ports.py"]
  adapters["packages/adapters"] --> ports
  adapters --> aport
  api --> adapters
  api --> eleven["packages/adapters/northcrest_adapters/elevenlabs_voice.py"]
  eleven --> elabs["ElevenLabs stream"]
```

Confirmed: the API imports the brain, the Personal Assistant Agent, repositories, and tenancy. The assistant package does not import adapters. Agents do not import adapters. The voice gateway does not import the database. `receptionist_voice.py` also imports `elevenlabs_voice.py` for the phone receptionist. It does not import the Personal Assistant service.

## Runtime: sign in and load the desk

```mermaid
flowchart TD
  login["POST /v1/session/login"] --> limit["apps/api/northcrest_api/rate_limit.py IP+email and email-only caps"]
  limit --> auth["apps/api/northcrest_api/auth.py issue_token"]
  auth --> fn["app_authenticate SQL"]
  fn --> cookie["nc_session cookie, Secure on HTTPS or production"]
  signupPage["apps/admin-web/app/signup/page.tsx"] --> signupPost["POST /v1/auth/signup"]
  signupPost --> signupLimit["apps/api/northcrest_api/rate_limit.py signup IP+email and IP caps"]
  signupLimit --> signupCheck["apps/api/northcrest_api/signup.py SignupFields"]
  signupCheck --> signupFn["app_self_signup SQL"]
  signupFn --> signupStore["packages/db/northcrest_db/signup_store.py"]
  signupStore --> cookie
  forgot["POST /v1/auth/forgot-password"] --> reset["apps/api/northcrest_api/password_reset.py"]
  reset --> hash["password_reset_tokens token_hash"]
  finish["POST /v1/auth/reset-password"] --> bump["users.session_version"]
  dash["GET /v1/dashboard"] --> me["read_session"]
  me --> live["app_session_user session_version"]
  live --> tx["packages/db/northcrest_db/session.py tenant_connection"]
  tx --> desk["DeskRepository"]
  desk --> pg[("Postgres RLS")]
```

Confirmed by `tests/test_api.py`, `tests/test_postgres.py`, `tests/test_session_cookie.py`, `tests/test_auth_rate_limit.py`, `tests/test_password_reset.py`, `tests/test_self_signup.py`, `tests/test_pilot_caps.py`, and `tests/test_tenant_isolation.py`.

## Runtime: public pricing

```mermaid
flowchart TD
  pricing["GET /pricing apps/admin-web/app/pricing/page.tsx"] --> screen["features/pricing/components/PricingScreen.tsx"]
  screen --> offer["features/pricing/offer.ts"]
  screen --> signup["/signup"]
  screen --> started["/get-started"]
  screen --> login["/login"]
```

Confirmed: the route sits outside `app/(desk)`, so `SessionProvider` does not mount and an anonymous visitor is not sent to `/login`. The page does not call the API. Buttons are links to the existing create-account and get-started flows. Desk plan storage stays `pilot`, `tier_1`, `tier_2`, and `tier_3` in `packages/core-domain/northcrest_core/entitlements.py`.

## Runtime: pilot caps

```mermaid
flowchart TD
  chat["POST /v1/assistant/threads/{id}/messages or /stream"] --> tokens["packages/db/northcrest_db/pilot_usage.py require_tokens"]
  tokens --> usage["model_usage totals"]
  tokens --> quotas["tenant_quotas override, else plan tier default"]
  mail["campaign, invite, mailbox reply, chat email"] --> emailCap["PilotUsage.claim_email"]
  sms["POST /v1/texting/threads/{id}/send"] --> smsCap["PilotUsage.claim_sms"]
  phone["POST /v1/webhooks/signalwire/voice and /voice/status"] --> voiceSvc["packages/sales/northcrest_sales/voice.py VoiceService"]
  deskVoice["POST /v1/assistant/threads/{id}/voice"] --> assistantVoice["packages/assistant/northcrest_assistant/service.py voice_session"]
  voiceSvc --> voiceCap["packages/db/northcrest_db/pilot_usage.py require_voice and record_voice_minutes"]
  assistantVoice --> voiceCap
  voiceCap --> voiceRow["pilot_outbound_usage channel voice"]
  voiceCap --> quotas
  admin["GET/PUT /v1/platform/quotas"] --> store["packages/db/northcrest_db/quota_store.py"]
  store --> quotas
```

## Runtime: plan entitlements

```mermaid
flowchart TD
  me["GET /v1/me"] --> session["current_user session cookie"]
  session --> read["packages/db/northcrest_db/entitlement_store.py TenantEntitlementStore"]
  read --> table[("tenant_entitlements RLS")]
  read --> catalog["packages/core-domain/northcrest_core/entitlements.py PlanCatalog"]
  gate["staff request to a gated /v1 path"] --> guard["apps/api/northcrest_api/feature_guard.py FeatureGuard"]
  guard --> catalog
  guard --> forbid["HTTP 403 when the flag is off"]
  panel["apps/admin-web/features/billing/PlanBillingPanel.tsx"] --> view["GET /v1/subscription"]
  panel --> checkout["POST /v1/subscription/checkout"]
  panel --> portal["POST /v1/subscription/portal"]
  view --> routes["apps/api/northcrest_api/subscription_routes.py"]
  checkout --> routes
  portal --> routes
  routes --> session
  routes --> saas["packages/adapters/northcrest_adapters/saas_subscription.py SaasSubscription"]
  saas --> billing["packages/adapters/northcrest_adapters/stripe_billing.py ProductSubscriptionBilling"]
  billing --> keys["packages/adapters/northcrest_adapters/stripe_idempotency.py"]
  keys --> http["packages/adapters/northcrest_adapters/stripe_http.py Idempotency-Key"]
  http --> stripe["Stripe Checkout or Billing Portal"]
  hook["POST /v1/webhooks/stripe"] --> verify["packages/adapters/northcrest_adapters/stripe_pay.py valid_stripe_signature"]
  verify --> claim["packages/db/northcrest_db/stripe_event_log.py StripeEventLog processing/done/failed"]
  verify --> parse["stripe_pay.py subscription parsers"]
  parse --> life["packages/adapters/northcrest_adapters/subscription_lifecycle.py SubscriptionLifecycle"]
  life --> decide["packages/core-domain/northcrest_core/subscription.py decide"]
  life --> map["STRIPE_PRICE_TIER_1/2/3"]
  life --> write["PlatformEntitlementStore.apply_subscription"]
  write --> table
  admin["PUT /v1/platform/quotas/{tenant_id}"] --> write
  desk["apps/admin-web/features/shell/nav.ts"] --> me
```

Confirmed by `tests/test_entitlements.py`, `tests/test_saas_subscription.py`, `apps/admin-web/features/shell/nav-features.test.ts`, and `apps/admin-web/features/billing/plan.test.ts`. The company comes from the session. A missing entitlements row resolves as `pilot`. `/settings/plan?plan=tier_2` (or `tier`) is the pricing-page handoff. Invoice Checkout payments stay on the same webhook and still record a card payment.

## Runtime: desk feedback

```mermaid
flowchart TD
  page["apps/admin-web/app/(desk)/feedback/page.tsx"] --> screen["apps/admin-web/features/feedback/FeedbackScreen.tsx"]
  screen --> post["POST /v1/feedback"]
  screen --> get["GET /v1/feedback"]
  post --> routes["apps/api/northcrest_api/feedback_routes.py"]
  get --> routes
  routes --> session["current_user session cookie"]
  post --> limit["apps/api/northcrest_api/rate_limit.py enforce feedback"]
  routes --> draft["packages/core-domain/northcrest_core/feedback.py FeedbackDraft"]
  routes --> store["packages/db/northcrest_db/feedback_store.py FeedbackStore"]
  store --> table[("product_feedback RLS")]
  post --> mail["packages/adapters/northcrest_adapters/feedback_mail.py"]
  mail --> smtp["SmtpMailer when EMAIL_* and APPLICATION_ALERT_EMAIL are set"]
```

Confirmed by `tests/test_feedback.py` and `apps/admin-web/features/feedback/__tests__/view.test.ts`. The tenant and user come from the session. A company id in the body is ignored.

## Runtime: first-run setup

```mermaid
flowchart TD
  gate["apps/admin-web/features/onboarding/components/FirstRunGate.tsx"] --> read["GET /v1/onboarding"]
  read --> routes["apps/api/northcrest_api/onboarding_routes.py"]
  routes --> svc["packages/onboarding/northcrest_onboarding/service.py OnboardingService"]
  svc --> store["packages/onboarding/northcrest_onboarding/store.py"]
  store --> row[("client_onboarding")]
  svc --> rename["UPDATE tenants name and config"]
  finish["POST /v1/onboarding/finish"] --> svc
  svc --> create["packages/workflows/northcrest_workflows/service.py create_workflow"]
  create --> graph[("tenant_workflows")]
  guide["GET /v1/onboarding/guide"] --> svc
  svc --> facts["packages/onboarding/northcrest_onboarding/guide.py"]
  open["Show me"] --> home["app/(desk)/assistant/page.tsx"]
```

Confirmed by `tests/test_onboarding.py`, `tests/test_onboarding_guide.py`, and `tests/test_onboarding_api.py`. The guide hides internal checks from anyone who is not a platform admin. The body `tenant_id` is ignored. A company that already has a row marked skipped or completed does not see the welcome again. Finish creates one draft and a second finish returns that same draft. Only the owner role can write. The lead job places catalog node F1. The other three jobs are drafts with no runnable node. `/workflows` and `/workflows/{id}` redirect to Home. The canvas components remain in `features/workflows` and are not linked from the desk.

## Runtime: simulated lead

```mermaid
flowchart TD
  form["Inbox form"] --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> sim["POST /v1/simulator/leads"]
  sim --> graph["lead_graph.py build_lead_graph"]
  graph --> score["LeadScorer"]
  score --> contact["ContactRepository.insert"]
  contact --> lead["LeadRepository.insert"]
  lead --> msg["MessageRepository.insert"]
  msg --> event["EventRepository.insert"]
  event --> pg[("messages and events partitions")]
```

The body `tenant_id` is ignored. `reject_body_tenant` keeps the session tenant. Confirmed by `test_simulated_lead_ignores_body_tenant`.

## Runtime: desk reads

```mermaid
flowchart TD
  page["Home, Command Center, Agents"] --> ports["lib/create-ports.ts"]
  ports --> api["API adapters"]
  ports --> mock["Mock adapters (NEXT_PUBLIC_DESK_ADAPTER=mock)"]
  api --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> dash["GET /v1/dashboard"]
  proxy --> me["GET /v1/me and GET /v1/settings"]
  dash --> repo["DeskRepository.metrics and activity"]
  repo --> pg[("agent_metrics, agent_activity")]
```

The metrics and fleet screens add no endpoints. The tenant comes from the session cookie on the proxy; the ports take no tenant argument.

## Runtime: dispatch calendar

```mermaid
flowchart TD
  page["app/(desk)/dispatch/page.tsx"] --> board["features/dispatch/components/DispatchBoard.tsx"]
  settings["app/(desk)/settings/page.tsx"] --> tabsUi["features/dispatch/components/CalendarTabsSetting.tsx"]
  board --> port["features/dispatch/ports.ts DispatchPort"]
  tabsUi --> port
  port --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> cal["GET /v1/dispatch/calendar"]
  proxy --> tabs["GET and PUT /v1/dispatch/tabs"]
  proxy --> meet["POST and PATCH /v1/dispatch/meetings"]
  proxy --> goal["POST and PATCH /v1/dispatch/goals"]
  cal --> routes["apps/api/northcrest_api/dispatch_routes.py"]
  tabs --> routes
  meet --> routes
  goal --> routes
  routes --> svc["packages/dispatch/northcrest_dispatch/service.py"]
  svc --> db["packages/db/northcrest_db/dispatch_store.py"]
  db --> appt[("appointments and jobs")]
  db --> tables[("team_meetings and quarterly_goals")]
  db --> cfg[("tenants.config.dispatch_calendar")]
```

`DispatchCalendar.board` reads the session role. A technician passes their user id into `DispatchCalendarStore.jobs`, which keeps rows where `technicians.user_id` matches. Owners and dispatchers pass no user filter. `reject_body_tenant` drops a body tenant id before a meeting or goal is written. `save_tabs` writes only the `dispatch_calendar` key. Confirmed by `tests/test_dispatch_calendar.py`, `tests/test_dispatch_api.py`, and `tests/test_dispatch_migration.py`.

The grid is `features/dispatch/components/month-grid.tsx`, `week-grid.tsx`, and `day-agenda.tsx`. It does not call a calendar vendor.

## Runtime: sales calendar

```mermaid
flowchart TD
  page["app/(desk)/sales/page.tsx"] --> desk["features/sales/components/SalesDesk.tsx"]
  desk --> calUi["features/sales/components/SalesCalendar.tsx"]
  calUi --> helpers["features/dispatch/public.ts"]
  calUi --> apiCall["GET /v1/sales/calendar"]
  apiCall --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> routes["apps/api/northcrest_api/sales_routes.py"]
  routes --> salesCal["packages/sales/northcrest_sales/appointments.py SalesAppointments"]
  salesCal --> access["packages/sales/northcrest_sales/access.py SalesAccess"]
  salesCal --> dispatch["packages/dispatch/northcrest_dispatch/service.py DispatchCalendar.appointments"]
  dispatch --> store["packages/db/northcrest_db/dispatch_store.py jobs"]
  store --> appt[("appointments, contacts, leads, jobs, technicians")]
```

`SalesAppointments.calendar` refuses any role `SalesAccess` refuses, then calls `DispatchCalendar.appointments`, which uses the same `jobs` query as the Dispatch board. A visit links to `/sales?lead=` and `/customers?contact=` when those ids are present. Confirmed by `tests/test_sales_appointments.py`, `tests/test_sales_calendar_api.py`, and `apps/admin-web/features/sales/__tests__/calendar.test.ts`.

## Runtime: Personal Assistant Agent chat

```mermaid
flowchart TD
  launcher["features/assistant/components/AssistantHost.tsx"] --> page["app/(desk)/assistant/page.tsx"]
  launcher --> panel["features/assistant/components/AssistantPanel.tsx"]
  page --> hook["features/assistant/hooks/use-assistant-thread.ts"]
  panel --> hook
  hook --> port["features/assistant/ports.ts AssistantPort"]
  port --> adapter["features/assistant/adapters/api-assistant-adapter.ts"]
  port --> mock["features/assistant/adapters/mock-assistant-adapter.ts"]
  adapter --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> routes["apps/api/northcrest_api/assistant_routes.py"]
  routes --> wire["apps/api/northcrest_api/assistant_wiring.py"]
  wire --> svc["packages/assistant/northcrest_assistant/service.py"]
  svc --> live["packages/assistant/northcrest_assistant/live_turn.py"]
  live --> loop["packages/assistant/northcrest_assistant/tool_loop.py"]
  loop --> lead["packages/adapters/northcrest_adapters/lead_writer.py"]
  lead --> contacts[("contacts and leads")]
  svc --> harness["packages/harness/northcrest_harness/assistant_turn.py"]
  svc --> graph["packages/assistant/northcrest_assistant/graph.py when ASSISTANT_LEGACY_GRAPH=1"]
  graph --> fleet["packages/adapters/northcrest_adapters/fleet_read.py"]
  graph --> model["MockModelAdapter or OpenAIModelAdapter"]
  graph --> steps["packages/assistant/northcrest_assistant/suggestions/chat_steps.py"]
  graph --> store["packages/adapters/northcrest_adapters/assistant_store.py"]
  store --> pg[("assistant_threads, assistant_messages, assistant_suggestions")]
  fleet --> pg
```

The desk chat defaults to `LiveTurn` and `ToolLoop`. The owner's message keeps phone and email so `create_lead` can save them on the contact. `ASSISTANT_LEGACY_GRAPH=1` keeps the LangGraph route. `OPENAI_API_KEY` empty selects `packages/adapters/northcrest_adapters/mock_model.py` on that route. A key selects `openai_model.py` with `ASSISTANT_MODEL`, default `gpt-6-luna`. The harness mock reply names the owner's text and still stores the thread. Suggestion cards still come from `PostgresFleetRead`. Confirmed by `tests/test_assistant_turn.py` and `tests/test_assistant_api.py`. Technician and platform admin receive 403. A body `tenant_id` is ignored. Tenant B cannot read tenant A's thread. Memory learning, approve/reject, and the outbox worker are not on this path. Spoken replies are the next diagram. The desk voice button uses `owner_voice.py` and stays on the mock speech ports when `ELEVENLABS_API_KEY` is empty.

## Runtime: spoken assistant reply

```mermaid
flowchart TD
  hook["features/assistant/hooks/use-assistant-thread.ts"] --> player["features/assistant/voice/reply-player.ts"]
  player --> apiVoice["features/assistant/voice/api-voice-adapter.ts"]
  player --> mockVoice["features/assistant/voice/mock-voice-adapter.ts"]
  apiVoice --> proxy["apps/admin-web/features/desk-proxy/forward.ts"]
  proxy --> routes["apps/api/northcrest_api/assistant_routes.py"]
  routes --> speech["packages/assistant/northcrest_assistant/speech.py"]
  speech --> voices["packages/assistant/northcrest_assistant/voices.py"]
  speech --> budget["packages/assistant/northcrest_assistant/voice_budget.py"]
  speech --> eleven["packages/adapters/northcrest_adapters/elevenlabs_voice.py"]
  eleven --> vendor["POST /v1/text-to-speech/{voice_id}/stream"]
  player --> engine["features/assistant/voice/web-audio-engine.ts"]
  player --> browser["features/assistant/voice/browser-speech.ts"]
```

`GET /v1/assistant/voice` and `POST /v1/assistant/voice` both go through the byte proxy. An empty `ELEVENLABS_API_KEY` makes `ReplySpeech.available` false and `speak` raises `VoiceUnavailable` before `ElevenLabsSynthesizer` is constructed. The POST then returns 503 `Voice unavailable`, and `ReplyPlayer` calls `BrowserSpeech`. A set key uses `ELEVENLABS_MODEL_ID` (default `eleven_multilingual_v2`) and the single catalog voice (`ELEVENLABS_VOICE_ID`, default Hailey `VrUPKj92idNr4XrmO032`). The tenant id is the session tenant. A body `tenant_id` is ignored. Audio is not written to Postgres. The API key is not in the JSON or the audio response. Confirmed by `tests/test_elevenlabs_voice.py`, `tests/test_assistant_voice_api.py`, `apps/admin-web/features/assistant/__tests__/player.test.ts`, and `apps/admin-web/features/desk-proxy/__tests__/forward.test.ts`. The voice gateway does not call ElevenLabs.

## Runtime: listen, auto-activate, and the phaser

```mermaid
flowchart TD
  button["features/assistant/components/ListenButton.tsx"] --> runtime["features/assistant/runtime.tsx"]
  setting["features/assistant/components/AutoActivateSetting.tsx"] --> pref["features/assistant/listen/api-listen-adapter.ts"]
  pref --> proxy["apps/admin-web/features/desk-proxy/forward.ts"]
  proxy --> route["apps/api/northcrest_api/assistant_routes.py PUT /v1/assistant/listen"]
  route --> svc["packages/assistant/northcrest_assistant/listen_preference.py"]
  svc --> repo["packages/adapters/northcrest_adapters/listen_preference.py"]
  repo --> pg[("assistant_listen_preferences")]
  runtime --> session["features/assistant/listen/listen-session.ts"]
  session --> mic["features/assistant/listen/mic-meter.ts"]
  session --> speech["features/assistant/listen/speech-input.ts"]
  mic --> phaser["features/assistant/components/VoicePhaser.tsx"]
  runtime --> thread["features/assistant/hooks/use-assistant-thread.ts"]
```

`SpeechToTextPort` in `packages/assistant/northcrest_assistant/ports.py` is still unimplemented. The desk uses `BrowserSpeechInput`. A missing recognizer returns `unsupported`. A `NotAllowedError` from `getUserMedia` returns `needs-gesture`, and `ListenGesturePrompt` asks for one tap. `auto_activate` defaults to false. The insert uses `app_tenant()`. Another tenant's session cannot read the row. Confirmed by `tests/test_listen_preference.py`, `tests/test_listen_preference_api.py`, and `apps/admin-web/features/assistant/__tests__/listen.test.ts`. The phaser reads `AnalyserNode` time-domain levels and draws bars while listening. `components/agent-orb/AgentOrb.tsx` draws the mascot from `public/agents/*.svg`. Idle drift, the listening ring, and the speaking glow are CSS on transform and opacity. `prefers-reduced-motion: reduce` stops those animations and uses `phaserMotion` `static` for the bars.

## Runtime: governing policy on a fleet hop and a desk chat

```mermaid
flowchart TD
  sim["POST /v1/simulator/leads"] --> runner["packages/agents/northcrest_agents/supervisor.py"]
  chat["POST /v1/assistant/threads/id/messages"] --> graph["packages/assistant/northcrest_assistant/graph.py"]
  runner --> screen["packages/governance/northcrest_governance/threats.py"]
  graph --> screen
  screen --> engine["packages/governance/northcrest_governance/engine.py"]
  engine --> verify["packages/governance/northcrest_governance/verifier.py"]
  verify --> store["packages/adapters/northcrest_adapters/governance_store.py"]
  store --> pg[("policy_versions, verifier_verdicts, audit_log")]
  settings["app/(desk)/settings/page.tsx"] --> panel["features/governance/GovernancePanel.tsx"]
  panel --> routes["apps/api/northcrest_api/governance_routes.py"]
  routes --> svc["packages/governance/northcrest_governance/service.py"]
  svc --> store
```

The tenant id is the session tenant. A body `tenant_id` is ignored. The worker claims outbox rows with `claim_pending_outbox` and does not bypass row-level security. Confirmed by `tests/test_governance_evals.py` and `tests/test_governance_migration.py`.

## Startup: governing documents

```mermaid
flowchart TD
  api["apps/api/northcrest_api/main.py"] --> runner["packages/agents/northcrest_agents/supervisor.py"]
  runner --> gate["packages/agents/northcrest_agents/compiler.py default_gate"]
  gate --> builtin["packages/governance/northcrest_governance/service.py GovernanceService.builtin"]
  builtin --> catalog["packages/governance/northcrest_governance/documents.py FileDocumentCatalog"]
  catalog --> finder["find_docs_root"]
  finder --> packaged["1. northcrest_governance/bundled_agents"]
  finder --> env["2. NORTHCREST_DOCS_ROOT"]
  finder --> repo["3. docs/agents"]
```

Importing the API compiles the fleet graphs, which builds the builtin governance service. That reads `CONSTITUTION.md` from package data first, then `NORTHCREST_DOCS_ROOT`, then `docs/agents`. `setup.py` copies `docs/agents` into the wheel. `infra/docker/Dockerfile.api` copies `docs/agents` into the build so that step can see them. The worker and the agent containers use that image. `infra/docker/Dockerfile.voice` is the Node voice gateway and does not read these files. Confirmed by `tests/test_governance_docs.py`.

## Runtime: Agents tab

```mermaid
flowchart TD
  page["app/(desk)/agents/page.tsx"] --> hub["features/agents-hub/AgentsHub.tsx"]
  hub --> chatPage["app/(desk)/agents/agentId/chat/page.tsx"]
  chatPage --> agentChat["features/agents-hub/AgentChat.tsx"]
  agentChat --> stream["POST /v1/assistant/threads/id/stream"]
  agentChat --> outbound["POST /v1/assistant/outbound"]
  outbound --> consent["ConsentRepository.granted"]
  stream --> live["AssistantService.iter_live"]
  live --> persona["AgentCatalog persona and LoadContext.records_for"]
  hub --> personality["GET and PUT /v1/assistant/agents/key/personality"]
  personality --> store["packages/adapters/northcrest_adapters/personality_store.py"]
  store --> pgPerson[("agent_personalities")]
  hub --> feed["features/agents-hub/activity.ts"]
  feed --> fleetPort["FleetFeedPort.getUpdates"]
  feed --> runs["GET /v1/workflows and GET /v1/workflows/id/runs"]
  page --> desk["features/agents-desk/AgentsDesk.tsx"]
  desk --> tree["features/agents-desk/AgentTree.tsx"]
  desk --> history["features/agents-desk/ChatHistory.tsx"]
  desk --> chat["features/assistant/components/ChatColumn.tsx"]
  tree --> catalog["GET /v1/assistant/agents"]
  catalog --> reg["packages/assistant/northcrest_assistant/agent_catalog.py"]
  history --> threads["GET POST PATCH DELETE /v1/assistant/threads"]
  desk --> voice["features/assistant/hooks/use-reply-speaker.ts"]
  voice --> speak["POST /v1/assistant/voice"]
  chat --> send["POST /v1/assistant/threads/id/messages"]
  send --> graph["packages/assistant/northcrest_assistant/graph.py"]
  threads --> store["packages/adapters/northcrest_adapters/assistant_store.py"]
  store --> pg[("assistant_threads and assistant_messages")]
  settings["features/agents-desk/DepartmentSettings.tsx"] --> put["PUT /v1/assistant/departments"]
  put --> access["packages/adapters/northcrest_adapters/department_access.py"]
  access --> dept[("assistant_department_access")]
```

Home `/` is the Personal Assistant chat, and it is the page after sign-in. `/assistant` and `/agents/assistant/chat` redirect there. Each hub orb opens that agent's chat: Personal Assistant stays on `/`, and the others open `/agents/{agentId}/chat`. The stream uses that agent's catalog persona and the fleet rows its tools read (`LoadContext.records_for`). Without a model key, receptionist and sales follow-up answer from those rows; other catalog agents use a short default line plus the same persona when a model is connected. Department agents start disabled. Opening a chat does not turn the department on. The chat shows that it is off, and an owner or admin can press Turn on, which calls `PUT /v1/assistant/departments`. A turned-off department still returns 403 on thread create. A send from the chat is `POST /v1/assistant/outbound`: the owner must confirm, then `ConsentRepository.granted` runs. A missing grant writes a blocked `messages` row. That row is the send. It does not place a live SMS, email, or call. Chats are `assistant_threads` rows for the session user and `agent_key`. Confirmed by `tests/test_agent_replies.py`, `tests/test_outbound.py`, `tests/test_agent_catalog.py`, `tests/test_agent_desk_api.py`, `tests/test_agent_chat_history.py`, and `features/agents-hub/__tests__/chips.test.ts`.

## Agent containers

```mermaid
flowchart LR
  compose["docker-compose.yml"] --> api["api"]
  compose --> worker["worker northcrest_worker/main.py"]
  worker --> briefings["northcrest_worker/briefings.py"]
  worker --> reminders["northcrest_worker/reminders.py"]
  compose --> voice["apps/voice-gateway/src/server.js"]
  compose --> intake["agent-intake serve.py"]
  compose --> quote["agent-quoting serve.py"]
  api --> pg[("postgres:16")]
  worker --> pg
```

Confirmed as files. Not deployed. `HttpAgentRuntime` is the swap point for AWS later. API, worker, and agent containers build from `infra/docker/Dockerfile.api`, which ships `docs/agents` inside the installed package. The voice gateway image does not load those files.

## Data

```mermaid
flowchart TD
  rev["alembic 0001 through 0008"] --> tables["uuid keys, numeric money, deleted_at, tsvector"]
  tables --> parts["events, messages, metric_samples RANGE partitions"]
  tables --> rls["RLS USING tenant_id = app_tenant"]
```

## File index

| Path | Responsibility |
|---|---|
| `alembic/versions/0001_initial.sql` | Schema |
| `alembic/versions/0002_rls_allows_soft_delete.py` | RLS stays on tenant id so soft delete can commit |
| `packages/db/northcrest_db/repositories.py` | Desk and lead repositories |
| `packages/db/northcrest_db/seed.py` | Fictional demo data |
| `packages/core-domain/northcrest_core/scoring.py` | Lead score |
| `packages/core-domain/northcrest_core/quoting.py` | Catalog pricing |
| `packages/core-domain/northcrest_core/consent.py` | Consent and quiet hours. A missing flag is not a grant |
| `packages/db/northcrest_db/consent_records.py` | Reads consent_records for one channel. Fail closed |
| `packages/sales/northcrest_sales/` | Sales board: stage, owner, and the numbers |
| `packages/sales/northcrest_sales/appointments.py` | Sales calendar. Sales access, then Dispatch visits |
| `packages/db/northcrest_db/sales_store.py` | Lead, quote, and invoice rows for that board |
| `apps/api/northcrest_api/sales_routes.py` | `/v1/sales`. Tenant from the session. `/calendar` reads Dispatch appointments |
| `apps/admin-web/features/sales/components/SalesCalendar.tsx` | Sales Calendar tab |
| `apps/admin-web/features/dispatch/public.ts` | Time zone and range helpers Sales may import |
| `docs/adr/0038-sales-calendar.md` | Sales calendar reads Dispatch appointments |
| `alembic/versions/0016_sales_stage.py` | Lead stage and `quotes.lead_id` |
| `packages/agents/northcrest_agents/lead_graph.py` | LangGraph lead capture |
| `packages/agents/northcrest_agents/studio.py` | Studio graph payload (backend only; the desk no longer uses it) |
| `packages/agents/northcrest_agents/serve.py` | Per-agent HTTP process |
| `apps/api/northcrest_api/main.py` | HTTP API |
| `apps/api/northcrest_api/team_routes.py` | Invite, accept, role change, remove. Company from the session |
| `apps/api/northcrest_api/team_channel_routes.py` | Department channels, thread messages, SMS fallback. Company from the session |
| `packages/team/northcrest_team/channels.py` | Channel desk and inbound teammate SMS |
| `packages/team/northcrest_team/mentions.py` | @mention parse. No model |
| `packages/team/northcrest_team/sms.py` | SMS fallback. Quiet hours and monthly cap |
| `packages/db/northcrest_db/team_channel_store.py` | Channel, thread, message, and route rows |
| `alembic/versions/0060_team_channels.py` | Team communication tables. Forced RLS |
| `apps/admin-web/features/team-channels/` | Teammates channels and the customer or job thread panel |
| `apps/api/northcrest_api/job_routes.py` | Job status. Technician limited to assigned jobs |
| `packages/team/northcrest_team/permissions.py` | StaffPolicy. Deny by default |
| `packages/db/northcrest_db/team_store.py` | Invite rows and the outbox letter |
| `alembic/versions/0015_personal_assistant_agent.py` | Personal Assistant row for every company |
| `alembic/versions/0020_team_access.py` | Admin role, staff_invites, last-owner trigger, claim function |
| `apps/admin-web/features/team/` | Team screen and join form |
| `docs/adr/0030-team-member-access.md` | Role stays on the user row |
| `apps/api/northcrest_api/dispatch_routes.py` | Dispatch calendar routes. Tenant from the session |
| `packages/dispatch/northcrest_dispatch/service.py` | Jobs, meetings, goals, and the company tab layout |
| `packages/db/northcrest_db/dispatch_store.py` | SQL for appointments, meetings, goals, and tenant config |
| `alembic/versions/0004_listen_preference.py` | Per-user assistant listen preference. Forced RLS |
| `alembic/versions/0005_dispatch_calendar.py` | Technician user link, meetings, goals, forced RLS |
| `apps/admin-web/features/dispatch/` | Desk calendar port, grid, and settings control |
| `docs/adr/0018-dispatch-calendar.md` | Dispatch calendar decision |
| `apps/api/northcrest_api/assistant_routes.py` | Personal Assistant Agent routes. Tenant from the session |
| `apps/api/northcrest_api/assistant_wiring.py` | Builds mock or OpenAI model, the assistant service, and the voice binding |
| `packages/assistant/northcrest_assistant/speech.py` | Reply speech: catalog, budget, synthesize or unavailable |
| `packages/assistant/northcrest_assistant/voices.py` | Voice catalog. One entry in this build |
| `packages/assistant/northcrest_assistant/voice_budget.py` | Character cap and per-tenant speak rate |
| `packages/adapters/northcrest_adapters/elevenlabs_voice.py` | Streaming text-to-speech. Key stays on the adapter. Desk replies and phone prompts |
| `packages/adapters/northcrest_adapters/stripe_http.py` | Stripe form POST with a caller-supplied Idempotency-Key |
| `packages/adapters/northcrest_adapters/stripe_idempotency.py` | Derives stable Stripe Idempotency-Key values |
| `docs/adr/0042-stripe-idempotency-keys.md` | Stripe create calls reuse a stable Idempotency-Key |
| `packages/sales/northcrest_sales/receptionist_speech.py` | Phone receptionist Play or Say, signed audio token, clip cache |
| `packages/ports/northcrest_ports/voice_cascade.py` | SttPort, LlmPort, TtsPort, CallControlPort. Call control has an off-by-default SignalWire transfer adapter |
| `packages/sales/northcrest_sales/receptionist/` | Call states, slots, and code guards. Not imported by live voice routes |
| `packages/adapters/northcrest_adapters/openai_voice_llm.py` | Streaming Chat Completions `LlmPort` for the receptionist. Not on live calls |
| `packages/sales/northcrest_sales/receptionist/benchmark.py` | Fake or live model benchmark. Writes a plain results table |
| `packages/sales/northcrest_sales/receptionist/after_call/` | After-call tool grader. Reads a finished call record. Not on live calls |
| `packages/adapters/northcrest_adapters/openai_after_call_grader.py` | OpenAI adapter for the after-call grader. Not on live calls |
| `apps/api/northcrest_api/receptionist_voice.py` | Wires the receptionist to ElevenLabsSynthesizer. Not the desk assistant |
| `apps/admin-web/features/assistant/voice/` | Player, gain ramps, browser fallback, voice port |
| `apps/admin-web/features/desk-proxy/forward.ts` | Desk proxy body as bytes |
| `apps/admin-web/features/desk-proxy/allowlist.ts` | Desk proxy allowlist: `/health` and `/v1/*` |
| `apps/admin-web/features/desk-proxy/public.ts` | Public desk proxy: forms, pay, unsubscribe, webhooks, mail OAuth callbacks, connector OAuth callbacks, bank-feed callback |
| `apps/admin-web/app/v1/[...path]/route.ts` | Public `/v1/*` forwarder on the desk host |
| `packages/adapters/northcrest_adapters/invite_mail.py` | Invite outbox plus SMTP when configured |
| `apps/admin-web/app/api/health/route.ts` | Desk healthcheck. No session |
| `apps/admin-web/features/desk-health/status.ts` | `{ok, version}` for the desk probe |
| `apps/api/northcrest_api/health.py` | API health payload. No hosting details |
| `apps/api/northcrest_api/docs_policy.py` | OpenAPI pages off unless local and `ENABLE_API_DOCS` |
| `docs/adr/0016-assistant-elevenlabs-voice.md` | ElevenLabs voice decision |
| `packages/assistant/northcrest_assistant/service.py` | Chat turn, threads, status, suggestion list |
| `packages/assistant/northcrest_assistant/graph.py` | LangGraph: load context, model, tools, save, next steps |
| `packages/adapters/northcrest_adapters/mock_model.py` | Scripted reply when `OPENAI_API_KEY` is empty |
| `packages/adapters/northcrest_adapters/openai_model.py` | Responses API. Key stays on the adapter |
| `packages/adapters/northcrest_adapters/assistant_store.py` | Thread, message, and suggestion rows |
| `packages/adapters/northcrest_adapters/fleet_read.py` | Fleet snapshot without customer phones or names |
| `alembic/versions/0003_main_assistant.py` | Assistant tables, partitions, forced RLS |
| `alembic/versions/0006_governance.py` | Policy, verdicts, quarantine, cost, kill switch, forced RLS, claim_pending_outbox |
| `alembic/versions/0007_agent_catalog.py` | Thread agent key and department access. Forced RLS. Follows 0006 |
| `alembic/versions/0008_agent_chat_history.py` | History index and 80-character title check on assistant_threads. Follows 0007 |
| `docs/adr/0021-agent-chat-history.md` | Nested folders and per-agent chat history |
| `docs/adr/0022-suggestion-chips-and-spoken-replies.md` | Suggestion chips, confirmed delete, and Hailey on the Agents tab |
| `packages/workflows/northcrest_workflows/` | F-node contract, registry, DAG check, executor, F1 graph |
| `alembic/versions/0009_workflow_engine.py` | Workflow catalog, graphs, runs, steps. Forced RLS. `leads.assigned_user_id` |
| `alembic/versions/0010_workflow_step_settings.py` | Per-step email, timeframe, delay, and notes. Forced RLS |
| `packages/workflows/northcrest_workflows/diagrams.py` | F1–F23 diagram steps and image hit boxes |
| `apps/admin-web/public/workflows/` | Diagram PNG and Excalidraw files |
| `apps/admin-web/features/workflows/components/DiagramView.tsx` | Diagram modal and step editor |
| `apps/api/northcrest_api/workflow_routes.py` | `/v1/workflows` catalog, CRUD, versions, diff, rollback, activate, run, `GET /{id}/live`, `POST /{id}/demo` |
| `packages/workflows/northcrest_workflows/spec.py` | WorkflowSpec, code adapter, hash, diff, projection |
| `alembic/versions/0012_workflow_specs.py` | `workflow_spec_versions`. Forced RLS |
| `apps/admin-web/features/workflows/` | Palette, canvas, config, test run, run history |
| `docs/adr/0023-langgraph-workflow-nodes.md` | LangGraph node contract and run rows |
| `packages/assistant/northcrest_assistant/agent_catalog.py` | Desk agent registry. Departments start off |
| `packages/adapters/northcrest_adapters/department_access.py` | Which departments a tenant has turned on |
| `apps/admin-web/features/agents-desk/` | Agents tab, department settings, profile |
| `docs/adr/0020-agents-tab.md` | Agents tab decision |
| `packages/governance/northcrest_governance/service.py` | Shared policy service for every agent |
| `packages/governance/northcrest_governance/documents.py` | Loads governing markdown from package data, NORTHCREST_DOCS_ROOT, or docs/agents |
| `setup.py` | Copies docs/agents into the wheel as northcrest_governance package data |
| `infra/docker/Dockerfile.api` | API, worker, and agent image. The API command is start-api.sh |
| `infra/docker/start-api.sh` | alembic upgrade head, seed, then uvicorn on 0.0.0.0 and PORT |
| `apps/api/northcrest_api/serve.py` | bind_host 0.0.0.0 and bind_port from PORT, default 8000 |
| `apps/api/northcrest_api/platform_db.py` | DATABASE_URL_PLATFORM. Startup fails when it is missing |
| `infra/docker/Dockerfile.voice` | Voice gateway. Does not load governing markdown |
| `packages/governance/northcrest_governance/engine.py` | Allow, require approval, or deny |
| `packages/governance/northcrest_governance/verifier.py` | Schema, policy, grounding, role, tenant, cost |
| `packages/governance/northcrest_governance/threats.py` | Injection, exfiltration, SQL, command, path, SSRF, size, encoding, abuse |
| `packages/adapters/northcrest_adapters/governance_store.py` | Postgres store. Tenant from the session setting |
| `apps/api/northcrest_api/governance_routes.py` | Owner routes under /v1/governance |
| `apps/admin-web/features/governance/GovernancePanel.tsx` | Owner settings for policy, terms, lessons, quarantine, kill switch |
| `apps/worker/northcrest_worker/main.py` | Claims outbox rows through claim_pending_outbox |
| `apps/worker/northcrest_worker/briefings.py` | Writes each company's due briefing from tenant_automation_settings |
| `apps/worker/northcrest_worker/reminders.py` | Sends due appointment reminder texts inside the company send window |
| `packages/core-domain/northcrest_core/send_window.py` | Allows an automated send only inside the local window, else the next opening |
| `packages/core-domain/northcrest_core/automation.py` | Validates timezone, briefing hours, reminder offsets, and the send window |
| `packages/db/northcrest_db/automation_store.py` | Reads and writes tenant_automation_settings and appointment_reminders |
| `apps/api/northcrest_api/automation_routes.py` | Owner GET/PUT /v1/automation/settings. Tenant from the session |
| `apps/admin-web/features/settings/AutomationScheduleForm.tsx` | Settings form for briefings, reminders, and the send window |
| `alembic/versions/0059_automation_schedule.py` | tenant_automation_settings, appointment_reminders, automation_tenants() |
| `alembic/versions/0061_observability_logs.py` | observability_events, prune_observability_events, platform read policies |
| `alembic/versions/0062_tenant_sms_onboarding.py` | tenant_sms_onboarding, app_sms_slug_taken |
| `alembic/versions/0063_saas_subscription.py` | subscription_status and Stripe event ledger |
| `alembic/versions/0064_voice_minute_caps.py` | voice channel on pilot_outbound_usage, monthly_voice_minute_limit on tenant_quotas |
| `alembic/versions/0065_user_avatars.py` | user_avatars personal profile photos, tenant row-level security |
| `alembic/versions/0068_stripe_event_processing.py` | stripe_events status processing, done, or failed |
| `alembic/versions/0069_invoice_checkout_sessions.py` | one live Checkout Session per invoice |
| `packages/adapters/northcrest_adapters/invoice_checkout.py` | Reuse or retire the invoice Checkout Session |
| `packages/db/northcrest_db/invoice_checkout_store.py` | invoice_checkout_sessions under row-level security |
| `docs/adr/0044-invoice-checkout-reuse.md` | One open Checkout Session per unpaid invoice |
| `alembic/versions/0070_sub_checkout_sessions.py` | one live subscription Checkout Session per company |
| `packages/adapters/northcrest_adapters/subscription_checkout.py` | Reuse or retire the company Checkout Session |
| `packages/db/northcrest_db/subscription_checkout_store.py` | subscription_checkout_sessions, platform role |
| `docs/adr/0045-subscription-checkout-reuse.md` | One open subscription Checkout Session per company |
| `docs/adr/0043-stripe-webhook-crash-recovery.md` | Stripe webhook events stay retryable until handling finishes |
| `alembic/versions/0071_receptionist_call_transfers.py` | receptionist_call_transfers status by call id, tenant row-level security |
| `apps/api/northcrest_api/observability_routes.py` | Platform admin GET /v1/admin/observability |
| `apps/admin-web/features/observability/ObservabilityScreen.tsx` | Platform admin /observability desk page |
| `apps/worker/northcrest_worker/webhook_checks.py` | Records whether webhook env vars are set |
| `docs/adr/0019-agent-self-governance.md` | Self-governance decision |
| `apps/admin-web/components/agent-orb/` | Agent mascot. CSS motion only. SVGs in `public/agents/` |
| `apps/admin-web/features/assistant/` | Desk port, panel, launcher, `/assistant` page |
| `docs/adr/0015-personal-assistant-agent.md` | Personal Assistant Agent decision |
| `apps/admin-web/app/(desk)/dashboard/page.tsx` | Command Center: KPIs, task volume, agent table, fleet and engineer feeds |
| `apps/admin-web/app/(desk)/assistant/page.tsx` | Home: Personal Assistant chat |
| `apps/admin-web/app/(desk)/agents/page.tsx` | Orb hub. A tap opens that agent's chat. Tone is in the chat header |
| `apps/admin-web/app/(desk)/agents/[agentId]/chat/page.tsx` | Per-agent chat. Personal Assistant redirects to `/` |
| `apps/admin-web/features/agents-hub/AgentChat.tsx` | Frosted chat, suggestion chips, tone menu, confirm-before-send |
| `packages/assistant/northcrest_assistant/outbound.py` | Owner send. Confirm required. Missing consent is blocked |
| `apps/admin-web/app/(desk)/fleets/page.tsx`, `engineers/page.tsx` | Redirect to `/agents` |
| `apps/admin-web/lib/create-ports.ts` | Chooses API or mock adapters for the desk ports |
| `apps/admin-web/features/onboarding/` | First-run setup for a company owner |
| `packages/onboarding/northcrest_onboarding/` | Setup service, plain-language jobs, and the client_onboarding store |
| `apps/api/northcrest_api/onboarding_routes.py` | GET and writes for /v1/onboarding |
| `alembic/versions/0017_client_onboarding.py` | client_onboarding table, forced RLS, skip backfill |
| `docker-compose.yml` | Local multi-container run |
| `docs/adr/0013-postgres-system-of-record.md` | Data decision |

## Runtime: tenant workflow

The node canvas and `WorkflowSpec` are cancelled as a product plan on 2026-12-15. See [Agent personas and avatars](docs/requirements/agent-personas-and-avatars.md). The diagram below traces code that is still in the tree. It is not a request to extend the canvas.

```mermaid
flowchart TD
  desk["apps/admin-web/features/workflows"] --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> routes["apps/api/northcrest_api/workflow_routes.py"]
  routes --> svc["packages/workflows/northcrest_workflows/service.py"]
  svc --> spec["spec.py WorkflowSpecAdapter"]
  spec --> versions[("workflow_spec_versions")]
  svc --> dag["dag.py validate_graph"]
  svc --> exec["executor.py"]
  exec --> f1["f1/node.py build_f1_graph"]
  f1 --> ports["f1/db_ports.py"]
  ports --> pg[("leads, contacts, consent_records, escalation_tasks")]
  exec --> store["store.py"]
  store --> runs[("workflow_runs and workflow_run_steps")]
```

Confirmed by `tests/test_workflow_api.py` and `tests/test_workflow_spec.py`. The body `tenant_id` is ignored. A save sends `base_version`. A stale save returns 409 and does not write. F1's internal node ids are the diagram ids, loaded from the stored spec. Handoff targets are recorded. F2–F23 can be saved on a draft. They are not invoked as graphs. The seeded JSON must match `WorkflowSpecAdapter.export_code`.

## Runtime: workflow module entitlements

These module routes belong to the cancelled node canvas. The code is still registered. A cleanup pass removes it. See [Agent personas and avatars](docs/requirements/agent-personas-and-avatars.md).

```mermaid
flowchart TD
  desk["ModuleDesk and WorkflowPicker"] --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> read["GET /v1/workflows/modules"]
  proxy --> trigger["POST /v1/workflows/modules/{module_key}/trigger"]
  proxy --> write["PUT /v1/platform/workflow-modules/{tenant_id}/{module_key}"]
  read --> svc["service.list_modules"]
  trigger --> gate["entitlements.require_enabled"]
  write --> admin["service.platform_admin"]
  admin --> grant["entitlements.set_entitlement"]
  svc --> app[("northcrest_app SELECT where tenant_id = app_tenant()")]
  gate --> app
  grant --> platform[("northcrest_platform INSERT and UPDATE any tenant")]
  app --> table[("tenant_workflow_modules")]
  platform --> table
  exec["executor.execute"] --> gate
```

Confirmed by `tests/test_workflow_modules.py`. A tenant owner, dispatcher, and technician receive 403 on the platform route. `northcrest_app` cannot insert. The platform admin can enable a module for another tenant. That tenant can trigger it. The session tenant still sees its own flag. A disabled module raises before a run is claimed.

The platform connection string is `DATABASE_URL_PLATFORM` (`apps/api/northcrest_api/platform_db.py`). API startup calls `load_settings`, which raises when that variable is missing. There is no localhost fallback. Migration `alembic/versions/0011_workflow_modules.py` creates `northcrest_platform` with no password unless `NORTHCREST_PLATFORM_DB_PASSWORD` is set for that run. Databases already stamped at `0011` do not run the body again.

## Runtime: API process start

```mermaid
flowchart TD
  image["infra/docker/Dockerfile.api"] --> script["infra/docker/start-api.sh"]
  script --> alembic["alembic upgrade head"]
  alembic --> seed["python -m northcrest_db.seed"]
  seed --> bind["apps/api/northcrest_api/serve.py bind_host and bind_port"]
  bind --> uvicorn["uvicorn northcrest_api.main:app on 0.0.0.0 and PORT"]
  uvicorn --> boot["lifespan calls auth.load_settings"]
  boot --> platform["apps/api/northcrest_api/platform_db.py"]
  platform --> health["GET /health"]
  desk["GET /api/backend/health"] --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> health
```

Confirmed by `tests/test_api_bind.py` and `tests/test_platform_database_url.py`. `PORT` defaults to 8000 only when it is unset. A missing `DATABASE_URL_PLATFORM` raises `RuntimeError` before the process serves. The desk's own probe is `GET /api/health`. The proxy allowlist also forwards `GET /api/backend/health` to the API `GET /health`.

LangGraph's Postgres checkpointer is not on this path. The run row and the step rows are the record. See `docs/adr/0023-langgraph-workflow-nodes.md`.

## Runtime: public health and the desk proxy gate

```mermaid
flowchart TD
  apiProbe["GET /health"] --> apiHealth["apps/api/northcrest_api/health.py HealthStatusFactory"]
  deskProbe["GET /api/health"] --> deskHealth["apps/admin-web/app/api/health/route.ts"]
  deskHealth --> deskStatus["apps/admin-web/features/desk-health/status.ts"]
  call["/api/backend/*"] --> gate["apps/admin-web/features/desk-proxy/allowlist.ts"]
  gate --> blocked["404 for any path other than /health or /v1/*"]
  gate --> forward["apps/admin-web/features/desk-proxy/forward.ts"]
  public["PUBLIC_BASE_URL /v1/*"] --> publicGate["apps/admin-web/features/desk-proxy/public.ts"]
  publicGate --> publicBlocked["404 unless form, pay, unsubscribe, webhook, mail OAuth callback, connector OAuth callback, or bank-feed callback"]
  publicGate --> publicRoute["apps/admin-web/app/v1/[...path]/route.ts"]
  publicRoute --> forward
  boot["apps/api/northcrest_api/main.py"] --> policy["apps/api/northcrest_api/docs_policy.py"]
  policy --> hidden["docs_url, redoc_url, and openapi_url are None"]
  policy --> shown["/docs, /redoc, /openapi.json when ENABLE_API_DOCS is true and NORTHCREST_ENV is local, dev, or development"]
```

`GET /health` and `GET /api/health` return `{ok, version}`. Confirmed by `tests/test_public_surface.py` and `apps/admin-web/features/desk-health/__tests__/status.test.ts`. The proxy returns 404 for `/docs`, `/redoc`, and `/openapi.json` without calling the API. Confirmed by `apps/admin-web/features/desk-proxy/__tests__/allowlist.test.ts`. Public form, pay, unsubscribe, SMS policy, and webhook paths keep `X-SignalWire-Signature` and the raw body. Mail OAuth callbacks `/v1/mail/gmail/callback` and `/v1/mail/outlook/callback`, connector OAuth callbacks `/v1/connections/{hubspot,salesforce,jobber,quickbooks}/callback`, and `/v1/bank-feed/callback` are forwarded with the query string; staff mail, connection, and bank-feed paths stay 404. Confirmed by `apps/admin-web/features/desk-proxy/__tests__/public.test.ts`. Docs stay unmounted unless `ENABLE_API_DOCS` is true and `NORTHCREST_ENV` is `local`, `dev`, or `development`.

## Runtime: phone receptionist speech

```mermaid
flowchart TD
  sw["SignalWire Voice"] --> answer["POST /v1/webhooks/signalwire/voice"]
  answer --> routes["apps/api/northcrest_api/voice_routes.py"]
  routes --> svc["packages/sales/northcrest_sales/voice.py VoiceService"]
  svc --> wire["apps/api/northcrest_api/receptionist_voice.py"]
  wire --> speech["packages/sales/northcrest_sales/receptionist_speech.py"]
  wire --> eleven["packages/adapters/northcrest_adapters/elevenlabs_voice.py"]
  speech --> cache["in-memory cache voice id + text hash"]
  speech --> twiml["Play when the clip is ready, else Say Polly.Joanna"]
  sw --> audio["GET /v1/webhooks/signalwire/voice/audio/token"]
  audio --> speech
  eleven --> vendor["POST /v1/text-to-speech/voice_id/stream"]
```

Confirmed by `tests/test_receptionist_speech.py` and `tests/test_voice.py`. A missing `ELEVENLABS_API_KEY`, `PUBLIC_BASE_URL`, or `SIGNALWIRE_SIGNING_KEY`, or an ElevenLabs error or timeout, returns `<Say voice="Polly.Joanna">`. The Play token is HMAC-SHA256 with `SIGNALWIRE_SIGNING_KEY` and expires in ten minutes. The Personal Assistant `ReplySpeech` path and the Node voice gateway are not on this path.

## Library: receptionist conversation core (not on the live call path)

```mermaid
flowchart TD
  ports["packages/ports/northcrest_ports/voice_cascade.py"] --> session["packages/sales/northcrest_sales/receptionist/session.py CallSession"]
  session --> machine["packages/sales/northcrest_sales/receptionist/state_machine.py"]
  session --> slots["packages/sales/northcrest_sales/receptionist/slots.py"]
  session --> guards["packages/sales/northcrest_sales/receptionist/guards.py"]
  session --> tools["packages/sales/northcrest_sales/receptionist/tools.py"]
  session --> verifier["packages/sales/northcrest_sales/receptionist/verifier.py"]
  session --> transfer["packages/sales/northcrest_sales/receptionist/transfer.py TransferControl"]
  session --> live["packages/sales/northcrest_sales/receptionist/live_transfer.py LiveTransfer"]
  live --> adapter["packages/adapters/northcrest_adapters/signalwire_transfer.py"]
  turn["packages/sales/northcrest_sales/receptionist/turn.py ReceptionistTurn"] --> session
  turn --> verifier
  turn --> label["packages/sales/northcrest_sales/receptionist/label.py"]
  turn --> ordinary["packages/sales/northcrest_sales/receptionist/ordinary.py"]
  verifier --> label
  verifier --> ordinary
  hooks["POST /v1/webhooks/signalwire/voice/core-transfer/*"] --> routes["apps/api/northcrest_api/core_transfer_routes.py"]
  routes --> live
```

`CallSession` takes the tenant id from the verified call. `begin_transfer` announces the hold line, then calls the transfer port. An emergency skips the hold line, speaks the safety line first, and uses an emergency follow-up if the callback message does not save. `run_tool` refuses model-requested tools while the emergency flag is set. Core-transfer webhooks stay off unless `RECEPTIONIST_LIVE_TRANSFER=1`. `voice.py` Gather paths do not import this adapter. Confirmed by `tests/test_receptionist_core.py`, `tests/test_receptionist_transfer_outcome.py`, and `tests/test_receptionist_live_transfer.py`.

## Library: receptionist LLM benchmark (not on the live call path)

```mermaid
flowchart TD
  cli["python3 -m northcrest_sales.receptionist.benchmark"] --> bench["packages/sales/northcrest_sales/receptionist/benchmark.py"]
  bench --> turn["packages/sales/northcrest_sales/receptionist/turn.py ReceptionistTurn"]
  turn --> fake["packages/sales/northcrest_sales/receptionist/fake_llm.py"]
  turn --> live["packages/adapters/northcrest_adapters/openai_voice_llm.py"]
  turn --> claude["packages/adapters/northcrest_adapters/anthropic_voice_llm.py"]
  live --> openai["OpenAI Chat Completions stream"]
  claude --> anthropic["Anthropic Messages stream"]
```

`--fake` uses `FakeReceptionistLlm` and needs no key. A live OpenAI run needs `OPENAI_API_KEY`. A live Claude run needs `ANTHROPIC_API_KEY`. `voice_routes.py` does not import this path. Confirmed by `tests/test_receptionist_llm.py`.

## Library: Deepgram Flux speech-to-text (not on the live call path)

```mermaid
flowchart TD
  port["packages/ports/northcrest_ports/voice_cascade.py SttPort"] --> adapter["packages/adapters/northcrest_adapters/deepgram_flux.py DeepgramFluxStt"]
  adapter --> flux["wss://api.deepgram.com/v2/listen"]
  live["scripts/deepgram_flux_live_check.py"] --> adapter
```

The adapter maps Flux `TurnInfo` events to domain speech events. `voice_routes.py` does not import it. Confirmed by `tests/test_deepgram_flux.py`. The live check runs only when `DEEPGRAM_LIVE_CHECK=1`.

## Library: receptionist after-call tool grader (not on the live call path)

```mermaid
flowchart TD
  cli["python3 -m northcrest_sales.receptionist.after_call"] --> parse["packages/sales/northcrest_sales/receptionist/after_call/parse.py"]
  parse --> grade["packages/sales/northcrest_sales/receptionist/after_call/grade.py grade_receptionist_tool_choices_after_call"]
  grade --> facts["packages/sales/northcrest_sales/receptionist/after_call/facts.py"]
  facts --> verifier["packages/sales/northcrest_sales/receptionist/verifier.py decide_receptionist_tool_call"]
  facts --> meaning["packages/sales/northcrest_sales/receptionist/after_call/meaning.py CallerMeaningPort"]
  grade --> verdict["packages/sales/northcrest_sales/receptionist/after_call/verdict.py decide_receptionist_turn_verdict_from_facts"]
  facts --> companyfacts["packages/sales/northcrest_sales/receptionist/after_call/company_facts.py"]
  verdict --> companyfacts
  facts --> guards["packages/sales/northcrest_sales/receptionist/guards.py"]
  grade --> prompt["packages/sales/northcrest_sales/receptionist/after_call/prompt.py"]
  prompt --> redact["packages/sales/northcrest_sales/receptionist/after_call/redact.py"]
  grade --> fake["packages/sales/northcrest_sales/receptionist/after_call/fake_model.py"]
  grade --> live["packages/adapters/northcrest_adapters/openai_after_call_grader.py"]
  live --> openai["OpenAI Chat Completions JSON"]
```

The CLI takes `--company-id` from the caller, not from the JSON file. `--fake` uses `FakeAfterCallGraderModel` and needs no key. A live run needs `OPENAI_API_KEY`. `voice_routes.py` and `voice.py` do not import this path. Confirmed by `tests/test_receptionist_after_call_grader.py`.

## Runtime: self-serve texting number

```mermaid
flowchart TD
  settings["apps/admin-web/app/(desk)/settings/phone-sms/page.tsx"] --> hub["features/phone-sms/PhoneSmsHub.tsx"]
  hub --> wizard["features/phone-sms/NumberOnboarding.tsx"]
  wizard --> available["GET /v1/settings/texting/numbers/available"]
  wizard --> submit["POST /v1/settings/texting/onboarding"]
  available --> routes["apps/api/northcrest_api/sms_onboarding_routes.py"]
  submit --> routes
  routes --> session["current_user session cookie"]
  session --> svc["packages/sales/northcrest_sales/sms_onboarding.py SmsOnboardingService"]
  svc --> factory["packages/adapters/northcrest_adapters/sms_provisioning_factory.py"]
  factory --> dry["DryRunNumberProvisioning when SIGNALWIRE_LIVE_PROVISIONING is off"]
  factory --> live["SignalWireNumberProvisioning when the flag is 1"]
  svc --> store["packages/db/northcrest_db/sms_onboarding_store.py"]
  store --> table[("tenant_sms_onboarding RLS")]
  store --> texting[("texting_settings.from_number")]
  public["GET /v1/sms-policy/{slug}"] --> resolve["app_resolve_sms_policy"]
  deskPublic["apps/admin-web/app/sms-policy/[slug]/page.tsx"] --> public
  admin["PUT /v1/platform/sms-onboarding/{tenant_id}"] --> platform["PlatformSmsOnboardingStore"]
  platform --> table
```

Confirmed by `tests/test_sms_onboarding.py` and `apps/admin-web/features/phone-sms/phone-sms-ui.test.tsx`. The company comes from the session. The public policy lookup returns no EIN. Dry-run provisioning is the default.

## Runtime: invite a team member

```mermaid
flowchart TD
  settings["apps/admin-web settings TeamSettings"] --> post["POST /v1/team/invites"]
  post --> policy["packages/team StaffPolicy"]
  policy --> store["packages/db team_store TeamStore"]
  store --> invites[("staff_invites RLS")]
  store --> mail["packages/adapters invite_mail DeskInviteMail"]
  mail --> outbox[("outbox topic staff.invite")]
  mail --> smtp["SmtpMailer when EMAIL_* is set"]
  post --> link["accept_url on the Team screen"]
  join["apps/admin-web/app/join"] --> accept["POST /v1/team/accept"]
  accept --> claim["app_claim_invite"]
  claim --> users[("users in the invite company")]
  claim --> cookie["issue_token same session cookie"]
```

Confirmed by `tests/test_team_api.py` and `tests/test_team_permissions.py`. The accept call ignores a company id in the body. The create response includes `accept_url`. SMTP sends the same link when email is configured.

## Runtime: team channel and SMS fallback

```mermaid
flowchart TD
  desk["apps/admin-web/features/team-channels/DepartmentDesk.tsx"] --> channels["GET /v1/team/channels"]
  desk --> post["POST /v1/team/threads/entity/messages"]
  customer["CustomersScreen or PipelineBoard"] --> panel["TeamThreadPanel.tsx"]
  panel --> post
  channels --> routes["apps/api/northcrest_api/team_channel_routes.py"]
  post --> routes
  routes --> guard["feature_guard teammates"]
  routes --> service["packages/team/northcrest_team/channels.py TeamChannels"]
  service --> parser["packages/team/northcrest_team/mentions.py MentionParser"]
  service --> store["packages/db/northcrest_db/team_channel_store.py"]
  store --> tables[("team_channels team_threads team_messages RLS")]
  service --> sms["packages/team/northcrest_team/sms.py TeamSmsFallback"]
  sms --> cap["packages/db/northcrest_db/pilot_usage.py claim_sms"]
  sms --> provider["apps/api/northcrest_api/intake_routes.py sms_provider"]
  provider --> signalwire["packages/adapters/northcrest_adapters/signalwire_sms.py"]
  sms --> routeRow[("team_sms_thread_routes")]
  hook["POST /v1/webhooks/signalwire/sms"] --> signature["intake_routes valid_signalwire_signature"]
  signature --> inbound["packages/team/northcrest_team/channels.py TeamInboundSms"]
  inbound --> routeRow
  inbound --> tables
  inbound --> lead["TextingService.receive only when no route"]
```

Confirmed by `tests/test_team_channels.py`. The webhook checks the signature, then a known teammate phone with a route is written as `source` `sms` and does not create a lead. No Slack or Teams path exists.

## Runtime: platform observability

```mermaid
flowchart TD
  desk["apps/admin-web/features/observability/ObservabilityScreen.tsx"] --> get["GET /v1/admin/observability"]
  get --> routes["apps/api/northcrest_api/observability_routes.py"]
  routes --> guard["platform_admin"]
  guard --> snap["packages/observability/northcrest_observability/snapshot.py ObservabilitySnapshot"]
  snap --> dash["packages/db/northcrest_db/observability_dashboard.py"]
  snap --> events["packages/db/northcrest_db/observability_store.py"]
  snap --> railway["packages/observability/northcrest_observability/railway.py"]
  dash --> tables[("tenants tenant_entitlements model_usage sms_messages appointment_reminders product_feedback")]
  events --> logs[("observability_events RLS")]
  apiErr["apps/api/northcrest_api/observability_capture.py"] --> recorder["packages/observability/northcrest_observability/recorder.py"]
  worker["apps/worker/northcrest_worker/reminders.py briefings.py webhook_checks.py"] --> recorder
  recorder --> logs
  prune["prune_observability_events"] --> logs
```

Confirmed by `tests/test_observability.py` and `apps/admin-web/features/observability/observability.test.ts`. A company owner receives 403. With no `RAILWAY_API_TOKEN`, railway status is `not_configured`.

## Runtime: personal profile photo

```mermaid
flowchart TD
  card["apps/admin-web/features/account/ProfileAvatar.tsx"] --> put["PUT /v1/account/avatar"]
  card --> del["DELETE /v1/account/avatar"]
  header["apps/admin-web/features/shell/TopBar.tsx and HomeHeader.tsx"] --> me["GET /v1/me avatar_url"]
  team["apps/admin-web/features/team/components/TeamScreen.tsx"] --> members["GET /v1/team members.avatar_url"]
  put --> routes["apps/api/northcrest_api/avatar_routes.py"]
  del --> routes
  me --> routes2["apps/api/northcrest_api/main.py me"]
  routes --> rules["packages/team/northcrest_team/avatars.py ProfileAvatars"]
  routes --> store["packages/db/northcrest_db/avatar_store.py AvatarStore"]
  routes2 --> store
  store --> table[("user_avatars bytea RLS")]
  routes --> ledger["action_log replace_profile_avatar or remove_profile_avatar"]
  img["GET /v1/account/avatar or GET /v1/team/members/id/avatar"] --> routes
  img --> table
```

Confirmed by `tests/test_profile_avatar.py` and `apps/admin-web/components/user-avatar/avatar.test.tsx`. The photo is the signed-in person's, not a company logo. Another company's session receives 404 for the image.

## Maintenance

When a route, table, or agent container is added, update this file and `docs/architecture/ARCHITECTURE.md` in the same change. Do not invent a path that has no file.

## Coverage limits

`tests/test_flows.py` compiles all 23 graphs and checks every decision label. Journey tests cover F2, F4, F5, F7, F19, F22, F23, and a chained run from F1. Phase-2 flows F15–F17 compile and route. They are not the inbox's default path.


## Owner-confirmed actions

`AssistantService.iter_live` starts a parallel proposal call (`actions.build_messages`, a keyword gate in `actions.wants_action`) while `LiveTurn` streams the reply. `_finish_proposal` stores each valid action through `PostgresActionStore.insert` and returns it in the final stream event as `actions`. `POST /v1/assistant/actions/{id}/confirm` builds `ActionService` with `PostgresActionStore`, `OwnerSend` and `SmtpMailer.from_env()`, locks the row, and writes `contacts`, `team_meetings`, `tasks` or sends email. Confirmed by `tests/test_assistant_actions.py` and `apps/admin-web/features/assistant/__tests__/actions.test.ts`.
