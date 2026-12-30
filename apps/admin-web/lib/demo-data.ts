/** Demo mode (NEXT_PUBLIC_DESK_ADAPTER=mock): fictional records so every screen has something to look at. */

type Json = Record<string, unknown>;

const STAFF = [
  { id: "u-owner", full_name: "Jordan Hale", role: "owner" },
  { id: "u-disp", full_name: "Casey Nguyen", role: "dispatcher" },
  { id: "u-tech", full_name: "Riley Brooks", role: "technician" },
];

function lead(
  id: string,
  name: string,
  source: string,
  stage: string,
  quote: string | null,
  invoice: string | null,
  balance: string | null,
  owner = 0,
): Json {
  const staff = STAFF[owner];
  return {
    id,
    name,
    phone: `702555${id.slice(-4)}`,
    email: `${name.split(" ")[0].toLowerCase()}@example.com`,
    source,
    campaign: source === "web" ? "Spring tune-up" : "",
    stage,
    lost_reason: stage === "lost" ? "Went with a cheaper bid" : "",
    owner_id: staff.id,
    owner_name: staff.full_name,
    quote_total: quote,
    quote_from: quote ? `Quote #${id.slice(-4)}` : "",
    invoice_total: invoice,
    balance_amount: balance,
  };
}

const leads: Json[] = [
  lead("l-1001", "Avery Collins", "web", "new", null, null, null),
  lead("l-1002", "Morgan Reyes", "call", "new", null, null, null, 1),
  lead("l-1003", "Taylor Brennan", "web_form", "contacted", null, null, null),
  lead("l-1004", "Sam Okafor", "call", "contacted", null, null, null, 1),
  lead("l-1005", "Dana Whitfield", "web", "quoted", "1,850.00", null, null),
  lead("l-1006", "Priya Shah", "call", "quoted", "620.00", null, null, 1),
  lead("l-1007", "Lee Navarro", "web", "won", "3,400.00", "3,400.00", "0.00"),
  lead("l-1008", "Jamie Ortiz", "web_form", "won", "980.00", "980.00", "480.00", 1),
  lead("l-1009", "Chris Delgado", "call", "lost", "2,200.00", null, null),
  lead("l-1010", "Alex Winters", "simulator", "new", null, null, null),
];

const jobs: { id: string; title: string; status: string; priority: string }[] = [
  { id: "j-1", title: "AC not cooling, Collins residence", status: "scheduled", priority: "high" },
  { id: "j-2", title: "Water heater install, Reyes", status: "scheduled", priority: "normal" },
  { id: "j-3", title: "Furnace tune-up, Brennan", status: "quoted", priority: "low" },
  { id: "j-4", title: "Duct repair, Whitfield", status: "quoted", priority: "normal" },
  { id: "j-5", title: "Thermostat swap, Shah", status: "en_route", priority: "normal" },
  { id: "j-6", title: "Leak under sink, Navarro", status: "arrived", priority: "high" },
  { id: "j-7", title: "Mini-split install, Ortiz", status: "in_progress", priority: "normal" },
  { id: "j-8", title: "Drain clearing, Okafor", status: "completed", priority: "low" },
  { id: "j-9", title: "Full system replace, Navarro", status: "paid", priority: "normal" },
  { id: "j-10", title: "Rooftop unit quote, Delgado", status: "lost", priority: "low" },
];

const invoices = [
  { id: "i-1", customer: "Lee Navarro", total: "3400.00", status: "paid", due: "2026-12-02" },
  { id: "i-2", customer: "Jamie Ortiz", total: "980.00", status: "partially paid", due: "2026-12-20" },
  { id: "i-3", customer: "Dana Whitfield", total: "1850.00", status: "sent", due: "2026-12-24" },
  { id: "i-4", customer: "Sam Okafor", total: "240.00", status: "overdue", due: "2026-11-28" },
  { id: "i-5", customer: "Taylor Brennan", total: "129.00", status: "draft", due: "2027-01-05" },
];

const inboxLeads = [
  { id: "d-1", full_name: "Avery Collins", problem: "AC blowing warm air", status: "new", tier: "A" },
  { id: "d-2", full_name: "Morgan Reyes", problem: "Water heater leaking", status: "new", tier: "A" },
  { id: "d-3", full_name: "Taylor Brennan", problem: "Annual furnace tune-up", status: "contacted", tier: "B" },
  { id: "d-4", full_name: "Priya Shah", problem: "Thermostat blank", status: "quoted", tier: "B" },
  { id: "d-5", full_name: "Alex Winters", problem: "Strange noise from vent", status: "new", tier: null },
];

function salesCalendar(path: string): Json {
  const params = new URLSearchParams(path.split("?")[1] ?? "");
  const anchor = params.get("anchor") || new Date().toISOString().slice(0, 10);
  const view = params.get("view") === "day" || params.get("view") === "month" ? params.get("view") : "week";
  const start = `${anchor}T16:00:00.000Z`;
  const end = `${anchor}T18:00:00.000Z`;
  return {
    timezone: "America/Los_Angeles",
    anchor,
    view,
    window: { start, end },
    appointments: [
      {
        id: "appt-collins",
        starts_at: start,
        ends_at: end,
        status: "booked",
        contact_id: "s1",
        contact_name: "Avery Collins",
        lead_id: "l-1001",
        job_type: "AC not cooling",
        technician_name: "Riley Brooks",
      },
    ],
  };
}

function board(): Json {
  const count = (stage: string) => leads.filter((row) => row.stage === stage).length;
  const sources = new Map<string, number>();
  for (const row of leads) sources.set(String(row.source), (sources.get(String(row.source)) ?? 0) + 1);
  return {
    leads,
    staff: STAFF,
    kpis: {
      lead_count: leads.length,
      by_source: [...sources].map(([source, n]) => ({ source, count: n })),
      collected: "4,380.00",
      pipeline: `${(1850 + 620).toLocaleString()}.00`,
      contact_rate: 0.7,
      quote_rate: 0.5,
      close_rate: count("won") / Math.max(1, count("won") + count("lost")),
      average_deal: "2,190.00",
      speed_to_lead_hours: 1.4,
      outstanding: "2,590.00",
    },
  };
}

const teamChannels = {
  channels: [
    { id: "ch-sales", slug: "sales", name: "Sales", kind: "department" },
    { id: "ch-dispatch", slug: "dispatch", name: "Dispatch", kind: "department" },
    { id: "ch-field", slug: "field", name: "Field", kind: "department" },
    { id: "ch-billing", slug: "billing", name: "Billing", kind: "department" },
  ],
  people: [
    {
      id: "u-owner",
      full_name: "Jordan Hale",
      handle: "jordan.hale",
      role: "owner",
      department: "billing",
      phone: "",
      sms_fallback_enabled: false,
    },
    {
      id: "u-disp",
      full_name: "Casey Nguyen",
      handle: "casey.nguyen",
      role: "dispatcher",
      department: "dispatch",
      phone: "",
      sms_fallback_enabled: false,
    },
    {
      id: "u-tech",
      full_name: "Riley Brooks",
      handle: "riley.brooks",
      role: "technician",
      department: "field",
      phone: "17025550188",
      sms_fallback_enabled: true,
    },
  ],
};

const teamMessages = [
  {
    id: "tm-1",
    author_user_id: "u-owner",
    author_name: "Jordan Hale",
    body: "@riley.brooks the condenser is loud",
    mentioned_user_ids: ["u-tech"],
    source: "desk",
    sms: [{ user_id: "u-tech", status: "sent", reason: "", provider_id: "mock" }],
    created_at: "2026-06-15T18:00:00Z",
  },
  {
    id: "tm-2",
    author_user_id: "u-tech",
    author_name: "Riley Brooks",
    body: "On my way",
    mentioned_user_ids: [],
    source: "sms",
    sms: [],
    created_at: "2026-06-15T18:04:00Z",
  },
];

const team = {
  members: STAFF.map((row) => ({
    id: row.id,
    full_name: row.full_name,
    email: `${row.full_name.split(" ")[0].toLowerCase()}@example.com`,
    role: row.role,
    role_label: row.role[0].toUpperCase() + row.role.slice(1),
    last_owner: row.role === "owner",
  })),
  invites: [{ id: "inv-1", email: "sky@example.com", role_label: "Technician", expires_at: "2026-12-30T00:00:00Z" }],
};

const recs = [
  {
    key: "overdue_invoices",
    weight: 90,
    title: "$420 overdue across 1 invoice(s)",
    why: "Older balances are harder to collect.",
    href: "/invoices",
  },
  { key: "quiet_leads", weight: 70, title: "2 lead(s) gone quiet", why: "No activity for 5 or more days.", href: "/sales" },
];
const insightsOverview = {
  briefing: {
    kind: "morning",
    text: "Good morning. Meetings today: Planning review. Open tasks: Call the supplier. Needs you: $420 overdue across 1 invoice(s); 2 lead(s) gone quiet.",
  },
  recommendations: recs,
  meetings: ["Planning review"],
  tasks: ["Call the supplier"],
  owed: 1260,
  paid_30d: 3400,
  open_leads: 6,
  unread: 3,
};
const insightsDetails = {
  inbox: [
    {
      id: "m1",
      contact_name: "Dana Whitfield",
      channel: "sms",
      category: "urgent",
      priority: 1,
      summary: "No heat since last night, please call.",
      draft_reply: "Hi Dana, thanks for flagging this. We are treating it as urgent and will call you shortly.",
      received_at: "2026-12-17T14:00:00Z",
    },
    {
      id: "m2",
      contact_name: "Marcus Reyes",
      channel: "email",
      category: "quote",
      priority: 2,
      summary: "How much for a new thermostat?",
      draft_reply: "Hi Marcus, thanks for asking. I will put an estimate together and send it over.",
      received_at: "2026-12-17T13:00:00Z",
    },
  ],
  finance: {
    owed: 1260,
    paid_30d: 3400,
    aging: { current: 840, "1-30": 420, "31-60": 0, "60+": 0 },
    cash_flow: { expected_in: 1260, of_which_overdue: 420, no_due_date: 0, expected_out: 540, net: 720 },
    unmatched: [
      { payment_id: "p1", amount: 420, confidence: "exact", matches: [{ invoice_id: "i1", contact_name: "Marcus Reyes", balance: 420 }] },
    ],
    overdue: [
      {
        id: "i1",
        contact_name: "Marcus Reyes",
        balance: 420,
        days_late: 12,
        follow_up: "Hi Marcus, a friendly reminder that $420.00 is 12 days past due. Let me know if you have any questions.",
      },
    ],
  },
  sales: {
    open: 6,
    quiet: [{ id: "l1", contact_name: "Dana Whitfield", problem: "Thermostat blank", idle_days: 9, tier: "A" }],
    new_top_tier: 1,
  },
  reputation: {
    count: 8,
    average: 4.5,
    needs_reply: [
      {
        id: "r1",
        contact_name: "Casey Lin",
        rating: 2,
        status: "asked",
        draft_reply:
          "Hi Casey, thank you for telling us. I am sorry we missed the mark, and I would like to make it right. Can I call you today?",
      },
    ],
    requests: [
      {
        contact_id: "c9",
        contact_name: "Dana Whitfield",
        draft: "Hi Dana, thanks for choosing us. On a scale of 1 to 5, how did we do? Reply with a number and any comments.",
      },
    ],
  },
  vendors: { renewing: [], monthly_cost: 540 },
  recommendations: recs,
};
const vendors = [
  {
    id: "v1",
    name: "Northwind Parts",
    category: "HVAC parts",
    contact_email: "",
    monthly_cost: 540,
    contract_end: "2027-01-20",
    status: "active",
    notes: "",
  },
];
const engineApprovals: Json[] = [
  {
    id: "eng-appr-1",
    run_id: "eng-run-1",
    step_key: "draft_gate",
    workflow_key: "lead_response",
    expires_at: "2027-01-02T12:00:00Z",
    approvers: ["owner", "admin"],
    can_answer: true,
    payload_hash: "demo",
    payload: {
      name: "Pat Lee",
      phone: "5550100300",
      message: "Our furnace makes a loud noise.",
      draft_message: "Hi Pat, we can look at that noise tomorrow morning.",
    },
  },
];
const engineTasks: Json[] = [
  {
    id: "eng-task-1",
    title: "Call back a new lead",
    assigned_role: "dispatcher",
    sla_due_at: null,
    escalation_level: 0,
    run_id: "eng-run-2",
    step_key: "callback_p3",
    context: {},
  },
];
const engineRuns: Json[] = [
  {
    id: "eng-run-1",
    workflow_key: "lead_response",
    status: "waiting",
    customer: "Pat Lee",
    channel: "text",
    dry_run: false,
    error: "",
    created_at: "2026-12-30T12:00:00Z",
  },
  {
    id: "eng-run-2",
    workflow_key: "lead_response",
    status: "waiting",
    customer: "Sam Ortiz",
    channel: "call",
    dry_run: false,
    error: "",
    created_at: "2026-12-30T11:00:00Z",
  },
];
const approvals = {
  pending: [
    {
      id: "act-demo-1",
      kind: "send_email",
      summary: "Email Jordan Ellis the revised estimate",
      details: { to: "jordan@example.com", subject: "Revised estimate", body: "Hi Jordan, here is the revised estimate we talked about." },
      status: "proposed",
      fields: { to: "jordan@example.com", subject: "Revised estimate", body: "Hi Jordan, here is the revised estimate we talked about." },
    },
  ],
  recent: [
    {
      id: "log-1",
      agent_key: "personal_assistant",
      tool: "create_task",
      level: 2,
      approval: "owner_request",
      summary: "Task saved: Call the supplier",
      state: "completed",
      error: "",
      created_at: "2026-12-17T16:05:00Z",
    },
    {
      id: "log-2",
      agent_key: "personal_assistant",
      tool: "schedule_meeting",
      level: 3,
      approval: "owner_request",
      summary: "Meeting scheduled: Planning review",
      state: "completed",
      error: "",
      created_at: "2026-12-17T15:40:00Z",
    },
    {
      id: "log-3",
      agent_key: "personal_assistant",
      tool: "issue_refund",
      level: 4,
      approval: "blocked",
      summary: "issue_refund",
      state: "rejected",
      error: "That needs the owner's own decision. Agents never do it.",
      created_at: "2026-12-17T15:10:00Z",
    },
  ],
};

const intakeOverview = {
  meta_ready: false,
  sources: [
    {
      id: "src-1",
      kind: "webhook",
      label: "Website quote form",
      key_hint: "x7Qa",
      page_id: null,
      active: true,
      last_received_at: "2026-12-16T18:20:00Z",
      created_count: 14,
      rejected_count: 1,
    },
    {
      id: "src-2",
      kind: "meta",
      label: "Facebook spring promo",
      key_hint: "",
      page_id: "100200300",
      active: true,
      last_received_at: null,
      created_count: 0,
      rejected_count: 0,
    },
  ],
  events: [
    { id: "ev-1", kind: "webhook", outcome: "created", reason: "", source_label: "Website quote form", created_at: "2026-12-16T18:20:00Z" },
    {
      id: "ev-2",
      kind: "webhook",
      outcome: "rejected",
      reason: "No usable phone or email",
      source_label: "Website quote form",
      created_at: "2026-12-16T17:02:00Z",
    },
  ],
};

const textingStatus = {
  provider: "mock",
  live: false,
  note: "No text provider is connected, so nothing is sent. Messages are recorded as sent to try the flow.",
  settings: {
    from_number: "",
    quiet_start: "20:00",
    quiet_end: "08:00",
    business_name: "Summit Peak Heating & Air",
    help_reply: "",
    timezone: "America/Denver",
  },
  automations: [
    {
      key: "new_lead",
      label: "First text to a new lead",
      body: "Hi {first_name}, this is {company}. Thanks for reaching out. Reply STOP to opt out.",
      enabled: false,
      delay_minutes: 0,
    },
    {
      key: "follow_up",
      label: "Follow-up if no reply",
      body: "Hi {first_name}, {company} here. Still need a hand? Reply STOP to opt out.",
      enabled: false,
      delay_minutes: 1440,
    },
  ],
  webhooks: { incoming: "https://example.test/v1/webhooks/signalwire/sms", status: "https://example.test/v1/webhooks/signalwire/status" },
  fields: ["first_name", "company"],
};

const smsOnboarding = {
  number_type: null,
  preferred_area_code: "",
  provisioned_phone_number: "",
  legal_business_name: "",
  ein_last4: "",
  business_address: "",
  website_url: "",
  contact_name: "",
  contact_email: "",
  contact_phone: "",
  opt_in_slug: "",
  hosted_policy_url: "",
  registration_status: "not_started",
  registration_label: "Not started",
  rejection_reason: "",
  live_provisioning: false,
  provisioner_live: false,
  webhooks: {
    sms_url: "https://example.test/v1/webhooks/signalwire/sms",
    voice_url: "https://example.test/v1/webhooks/signalwire/voice",
    status_url: "https://example.test/v1/webhooks/signalwire/status",
  },
};

const smsAvailable = {
  items: [
    { phone_number: "+18335550101", friendly_name: "(833) 555-0101", number_type: "toll_free", region: "" },
    { phone_number: "+18335550102", friendly_name: "(833) 555-0102", number_type: "toll_free", region: "" },
  ],
  live: false,
  number_type: "toll_free",
  area_code: "",
};

const setupStatus = {
  items: [
    {
      id: "signalwire",
      name: "Texting (SignalWire)",
      purpose: "Send and receive texts with leads.",
      ready: false,
      env: [
        { name: "SIGNALWIRE_PROJECT_ID", set: false, optional: false },
        { name: "SIGNALWIRE_API_TOKEN", set: false, optional: false },
        { name: "SIGNALWIRE_SPACE", set: false, optional: false },
        { name: "SIGNALWIRE_SIGNING_KEY", set: false, optional: false },
        { name: "PUBLIC_BASE_URL", set: true, optional: false },
      ],
      urls: [{ label: "Incoming texts", value: "https://example.test/v1/webhooks/signalwire/sms" }],
      steps: ["Create a SignalWire account and buy or port a number.", "Register your business for carrier approval (A2P 10DLC)."],
    },
  ],
};

function homeOverview(): unknown {
  const soon = (hours: number) => new Date(Date.now() + hours * 3_600_000).toISOString();
  return {
    month: { revenue: "18450.00", sales: 12, new_leads: 31, goal: "50000.00", percent_of_goal: 37 },
    upcoming: [
      { kind: "meeting", title: "Quote walkthrough, Fox Dental", starts_at: soon(20) },
      { kind: "appointment", title: "Furnace tune-up", starts_at: soon(44) },
    ],
    lead_feed: [
      { id: "f1", source: "google_ads", created_at: soon(-0.4), name: "Dana Whitaker" },
      { id: "f2", source: "instagram", created_at: soon(-2), name: "Mateo Ruiz" },
      { id: "f3", source: "direct", created_at: soon(-5), name: "Priya Anand" },
    ],
  };
}

const observabilityFixture = {
  health: {
    version: "dev",
    commit: "dev",
    environment: "local",
    uptime_seconds: 12,
    railway: { status: "not_configured" },
  },
  funnel: {
    tenants_by_tier: { pilot: 1, tier_1: 0, tier_2: 0, tier_3: 1 },
    recent_signups: [{ name: "Summit Peak Home Services", slug: "summit-peak", plan_tier: "tier_3", created_at: "2026-12-01T00:00:00Z" }],
    usage: {
      tokens_today: 0,
      tokens_month: 0,
      emails_month: 0,
      sms_month: 0,
      voice_minutes_month: 0,
      companies: [],
    },
  },
  sms: {
    inbound: 0,
    outbound: 0,
    delivered: 0,
    blocked: 0,
    failed: 0,
    reminders_sent: 0,
    reminders_failed: 0,
    quiet_hours_deferred: 0,
    reminder_holds: 0,
    feedback_count: 0,
    feedback_average: null,
  },
  errors: { count_24h: 0, count_7d: 0, recent: [], runs: [] },
  retention_days: 21,
};

function route(path: string): unknown | undefined {
  const clean = path.split("?")[0].replace(/^\/+/, "/");
  if (clean === "/v1/sales") return board();
  if (clean === "/v1/sales/calendar") return salesCalendar(path);
  if (clean === "/v1/jobs") return { items: jobs };
  if (clean === "/v1/intake/sources") return intakeOverview;
  if (clean === "/v1/leads/options")
    return {
      technicians: [
        { id: "tech-1", name: "Riley Brooks" },
        { id: "tech-2", name: "Casey Nguyen" },
      ],
    };
  if (clean === "/v1/setup/status") return setupStatus;
  if (clean === "/v1/setup/progress") {
    const steps = [
      {
        id: "customers",
        label: "Add your customers",
        why: "Bring in your contact list so the app knows who you work with.",
        href: "/import",
        done: true,
      },
      {
        id: "email",
        label: "Connect your email",
        why: "See customer emails next to their jobs, and reply from here.",
        href: "/mail",
        done: false,
      },
      { id: "form", label: "Put a form on your website", why: "Every answer becomes a lead in Sales.", href: "/marketing", done: true },
      {
        id: "phone",
        label: "Turn on the phone receptionist",
        why: "Missed calls are answered and saved as leads.",
        href: "/settings",
        done: false,
      },
      { id: "invoice", label: "Send your first invoice", why: "Get paid faster with a pay link.", href: "/invoices", done: true },
    ];
    return { steps, done: 3, total: 5, next: "email" };
  }
  if (clean === "/v1/devices/status")
    return { provider: "mock", live: false, devices: 0, note: "No push provider is connected yet, so notifications are only recorded." };
  if (clean === "/v1/texting/status") return textingStatus;
  if (clean === "/v1/texting/threads") return { items: [] };
  if (clean === "/v1/settings/texting/onboarding") return smsOnboarding;
  if (clean === "/v1/settings/texting/numbers/available") return smsAvailable;
  if (clean === "/v1/invoices") return { items: invoices };
  if (clean === "/v1/dashboard") return { leads: inboxLeads };
  if (clean === "/v1/team") return team;
  if (clean === "/v1/team/channels") return teamChannels;
  if (/^\/v1\/team\/threads\/(channel|customer|job)\/[^/]+\/messages$/.test(clean)) return { messages: teamMessages };
  if (clean === "/v1/assistant/approvals") return approvals;
  if (clean === "/v1/engine/approvals") return { items: engineApprovals };
  if (clean === "/v1/engine/tasks") return { items: engineTasks };
  if (clean === "/v1/engine/runs") return { items: engineRuns };
  if (clean === "/v1/home/overview") return homeOverview();
  if (clean === "/v1/insights/overview") return insightsOverview;
  if (clean === "/v1/insights/details") return insightsDetails;
  if (clean === "/v1/insights/briefing-email") return { enabled: false };
  if (clean === "/v1/insights/vendors") return { items: vendors };
  if (clean === "/v1/feedback") return { items: [], scope: "company" };
  if (clean === "/v1/admin/observability") return observabilityFixture;
  if (clean === "/v1/subscription")
    return {
      plan_tier: "tier_3",
      subscription_status: "active",
      stripe_customer: true,
      can_checkout: false,
      stripe_configured: false,
      prices_configured: { tier_1: false, tier_2: false, tier_3: false },
    };
  if (clean === "/v1/automation/settings")
    return {
      timezone: "America/Los_Angeles",
      morning_briefing_hour: 6,
      evening_briefing_hour: 17,
      briefings_enabled: true,
      appointment_reminders_enabled: true,
      appointment_reminder_offsets_hours: [24, 2],
      send_window_start_hour: 9,
      send_window_end_hour: 19,
    };
  return undefined;
}

function mutate(path: string, init: RequestInit): unknown | undefined {
  const body = init.body ? (JSON.parse(String(init.body)) as Json) : {};
  const stage = path.match(/^\/v1\/sales\/leads\/([^/]+)\/stage$/);
  if (stage) {
    const row = leads.find((item) => item.id === stage[1]);
    if (row) {
      row.stage = body.stage;
      row.lost_reason = body.lost_reason ?? "";
    }
    return {};
  }
  const status = path.match(/^\/v1\/jobs\/([^/]+)\/status$/);
  if (status) {
    const row = jobs.find((item) => item.id === status[1]);
    if (row) row.status = String(body.status);
    return {};
  }
  const decide = path.match(/^\/v1\/engine\/approvals\/([^/]+)\/decide$/);
  if (decide) {
    engineApprovals.splice(0, engineApprovals.length, ...engineApprovals.filter((item) => item.id !== decide[1]));
    return { status: "waiting" };
  }
  const finished = path.match(/^\/v1\/engine\/runs\/([^/]+)\/tasks\/([^/]+)\/complete$/);
  if (finished) {
    engineTasks.splice(0, engineTasks.length, ...engineTasks.filter((item) => item.run_id !== finished[1]));
    return { status: "succeeded" };
  }
  if (path === "/v1/leads") {
    leads.unshift({ ...leads[0], id: `lead-new-${leads.length}`, name: String(body.name ?? "New lead"), stage: "new", lost_reason: "" });
    return { lead_id: leads[0].id, message: body.visit_at ? "Lead added and visit booked" : "Lead added" };
  }
  if (/^\/v1\/leads\/[^/]+\/visit$/.test(path)) return { message: "Visit booked" };
  if (path === "/v1/simulator/leads") return { tier: "A", score: 82 };
  if (path === "/v1/automation/settings") return { message: "Automation schedule saved", ...body };
  if (path === "/v1/subscription/checkout" || path === "/v1/subscription/portal") return { url: "https://billing.stripe.test/session" };
  if (path === "/v1/team/channels") return { id: "ch-new", slug: "night-crew", name: String(body.name ?? "Night crew"), kind: "custom" };
  if (/^\/v1\/team\/threads\/(channel|customer|job)\/[^/]+\/messages$/.test(path)) {
    return {
      message: {
        id: "tm-new",
        author_user_id: "u-owner",
        author_name: "Jordan Hale",
        body: String(body.body ?? ""),
        mentioned_user_ids: [],
        source: "desk",
        sms: [],
        created_at: new Date().toISOString(),
      },
    };
  }
  if (path.split("?")[0] === "/v1/account/avatar") return { avatar_url: null };
  if (/^\/v1\/team\/members\/[^/]+\/sms-fallback$/.test(path)) {
    return { id: path.split("/")[4], phone: String(body.phone ?? ""), sms_fallback_enabled: Boolean(body.sms_fallback_enabled) };
  }
  if (path === "/v1/feedback") {
    return {
      item: {
        id: "fb-demo",
        user_id: "u-owner",
        rating: body.rating ?? null,
        category: body.category ?? "general",
        message: String(body.message ?? ""),
        created_at: new Date().toISOString(),
      },
    };
  }
  return {};
}

/** Returns a fixture for a known path, or undefined so the caller can go to the real API. */
export function demoResponse(path: string, init?: RequestInit): unknown | undefined {
  const method = (init?.method ?? "GET").toUpperCase();
  return method === "GET" ? route(path) : mutate(path, init ?? {});
}
