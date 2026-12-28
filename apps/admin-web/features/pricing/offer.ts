/** Published prices and what each plan includes. The desk still stores pilot, tier_1, tier_2, and tier_3. */

export const PLAN_ORDER = ["starter", "growth", "pro", "enterprise"] as const;

export type PlanId = (typeof PLAN_ORDER)[number];

export const MODULES = {
  assistant: "Assistant",
  command_center: "Command Center",
  email: "Email",
  calendar: "Calendar & Dispatch",
  sales: "Sales / Leads",
  customers: "Customers / Imports",
  feedback: "Feedback",
  finance: "Finance / Invoicing",
  teammates: "Teammates",
  marketing: "Marketing campaigns",
  receptionist: "24/7 AI Receptionist",
  studio: "Studio",
  workflows: "Workflows",
  approvals: "Approvals",
  governance: "Governance",
  sla: "Custom SLA",
  onboarding: "Dedicated onboarding",
  multi_brand: "Multi-entity / multi-brand texting",
  custom_usage: "Custom usage bundles",
} as const;

export type ModuleId = keyof typeof MODULES;

export const MODULE_ORDER = Object.keys(MODULES) as ModuleId[];

const CORE: readonly ModuleId[] = ["assistant", "command_center", "email", "calendar", "sales", "customers", "feedback", "finance"];

export type UsageCaps = {
  smsPerMonth: number;
  emailsPerMonth: number;
  tokensPerMonth: number;
  tokensPerDay: number;
  voiceMinutesPerMonth: number;
};

export type PlanCta = {
  label: string;
  href: "/signup" | "/get-started";
};

export type Plan = {
  id: PlanId;
  name: string;
  audience: string;
  priceCents: number | null;
  fromCents: number | null;
  popular: boolean;
  inherits: PlanId | null;
  adds: readonly ModuleId[];
  usage: UsageCaps | null;
  highlights: readonly string[];
  cta: PlanCta;
};

export const SIGN_IN = { label: "Sign in", href: "/login" } as const;
export const CREATE_ACCOUNT = { label: "Create account", href: "/signup" } as const;
export const TALK = { label: "Talk with us", href: "/get-started" } as const;

export const PROMISES = [
  { id: "seats", title: "Unlimited seats", detail: "No per-tech charge for office or field logins." },
  { id: "term", title: "Month to month", detail: "No annual lock-in on Starter, Growth, or Pro." },
  { id: "export", title: "One-click export", detail: "The owner downloads the company data from Settings." },
  { id: "entity", title: "One entity, one brand", detail: "One legal entity and one registered texting brand per company." },
] as const;

export const PLANS: readonly Plan[] = [
  {
    id: "starter",
    name: "Starter",
    audience: "Best for small 1–5 truck shops",
    priceCents: 12_900,
    fromCents: null,
    popular: false,
    inherits: null,
    adds: CORE,
    usage: {
      smsPerMonth: 200,
      emailsPerMonth: 500,
      tokensPerMonth: 3_000_000,
      tokensPerDay: 250_000,
      voiceMinutesPerMonth: 100,
    },
    highlights: ["Unlimited seats", "Core OS, from Assistant through Feedback", "Finance and invoicing"],
    cta: CREATE_ACCOUNT,
  },
  {
    id: "growth",
    name: "Growth",
    audience: "Best for 6–15 truck shops",
    priceCents: 24_900,
    fromCents: null,
    popular: true,
    inherits: "starter",
    adds: ["teammates", "marketing"],
    usage: {
      smsPerMonth: 500,
      emailsPerMonth: 2_000,
      tokensPerMonth: 8_000_000,
      tokensPerDay: 500_000,
      voiceMinutesPerMonth: 400,
    },
    highlights: ["Everything in Starter", "Teammates", "Marketing campaigns"],
    cta: CREATE_ACCOUNT,
  },
  {
    id: "pro",
    name: "Pro",
    audience: "Best for large 16–25 truck shops",
    priceCents: 44_900,
    fromCents: null,
    popular: false,
    inherits: "growth",
    adds: ["receptionist", "studio", "workflows", "approvals", "governance"],
    usage: {
      smsPerMonth: 1_500,
      emailsPerMonth: 5_000,
      tokensPerMonth: 20_000_000,
      tokensPerDay: 1_000_000,
      voiceMinutesPerMonth: 1_000,
    },
    highlights: ["Everything in Growth", "24/7 AI Receptionist and Studio", "Workflows, Approvals, and Governance"],
    cta: CREATE_ACCOUNT,
  },
  {
    id: "enterprise",
    name: "Enterprise",
    audience: "25+ trucks and multi-location shops",
    priceCents: null,
    fromCents: 89_900,
    popular: false,
    inherits: "pro",
    adds: ["sla", "onboarding", "multi_brand", "custom_usage"],
    usage: null,
    highlights: [
      "Everything in Pro",
      "Custom SLA and dedicated onboarding",
      "Multi-entity and multi-brand texting",
      "Custom usage bundles",
    ],
    cta: TALK,
  },
];

export const FAQS = [
  {
    id: "quickbooks",
    question: "Can I switch and still keep QuickBooks?",
    answer:
      "Yes. The desk can send invoices you have already sent, and the payments recorded on them, to QuickBooks Online. It does not edit or delete what is already in QuickBooks. Contacts come in through the import wizard, from a spreadsheet or from HubSpot, Salesforce, or Jobber. If you leave, the owner downloads the company data from Settings in one click.",
  },
  {
    id: "number",
    question: "Can I keep the shop phone number?",
    answer:
      "Yes. Texting and the receptionist use a SignalWire number. Setup includes porting the number you already use, or buying a new one. Carrier registration for texting is still required. Starter, Growth, and Pro each include one phone brand.",
  },
  {
    id: "term",
    question: "Do I have to sign an annual contract?",
    answer: "No. Starter, Growth, and Pro are month to month, with no annual lock-in. Enterprise is a custom agreement, from $899 a month.",
  },
  {
    id: "seats",
    question: "Are unlimited seats a per-tech charge in disguise?",
    answer:
      "No. You do not pay for each technician or each office login. Fair use on Starter, Growth, and Pro is one legal entity and one registered texting brand per company. A second entity, a second brand, or a shop past about 25 trucks is Enterprise.",
  },
  {
    id: "entity",
    question: "What counts as one company?",
    answer:
      "One company is one legal entity. That company gets unlimited seats, one registered texting brand, and the usage caps printed on the plan. More than one entity or more than one brand is Enterprise, with a custom usage bundle.",
  },
] as const;

export type ComparisonCell = { planId: PlanId; text: string };

export type ComparisonRow = {
  id: string;
  label: string;
  cells: readonly ComparisonCell[];
};

export type ComparisonGroup = {
  id: string;
  title: string;
  rows: readonly ComparisonRow[];
};

const PLAN_BY_ID = new Map(PLANS.map((plan) => [plan.id, plan]));

export function planById(id: PlanId): Plan {
  const plan = PLAN_BY_ID.get(id);
  if (!plan) throw new Error(`Unknown plan ${id}`);
  return plan;
}

export function modulesFor(id: PlanId): ModuleId[] {
  const chain: Plan[] = [];
  let current: Plan | undefined = planById(id);
  const guard = new Set<PlanId>();
  while (current && !guard.has(current.id)) {
    guard.add(current.id);
    chain.unshift(current);
    current = current.inherits ? planById(current.inherits) : undefined;
  }
  const seen: ModuleId[] = [];
  for (const plan of chain) {
    for (const moduleId of plan.adds) {
      if (!seen.includes(moduleId)) seen.push(moduleId);
    }
  }
  return seen;
}

export function money(cents: number): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(cents / 100);
}

export function count(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

/** Compact form for token caps: 250000 → 250K, 3000000 → 3M. */
export function compact(value: number): string {
  if (value % 1_000_000 === 0) return `${value / 1_000_000}M`;
  if (value >= 100_000 && value % 1_000 === 0) return `${value / 1_000}K`;
  return count(value);
}

export function priceAmount(plan: Plan): string {
  return plan.priceCents == null ? "Custom" : money(plan.priceCents);
}

export function priceNote(plan: Plan): string {
  return plan.fromCents == null ? "per month" : `${money(plan.fromCents)}+/mo`;
}

export function usageLine(plan: Plan): string {
  const usage = plan.usage;
  if (!usage) return "Custom usage bundles";
  const tokens = `${compact(usage.tokensPerMonth)} AI tokens (${compact(usage.tokensPerDay)}/day)`;
  return `${count(usage.smsPerMonth)} SMS, ${count(usage.emailsPerMonth)} emails, ${tokens}, ${count(usage.voiceMinutesPerMonth)} voice min/mo`;
}

function cells(textFor: (plan: Plan) => string): ComparisonCell[] {
  return PLANS.map((plan) => ({ planId: plan.id, text: textFor(plan) }));
}

function term(id: string, label: string, textFor: (plan: Plan) => string): ComparisonRow {
  return { id, label, cells: cells(textFor) };
}

export function comparisonGroups(): ComparisonGroup[] {
  const included = new Map(PLANS.map((plan) => [plan.id, new Set(modulesFor(plan.id))]));
  return [
    {
      id: "modules",
      title: "Modules",
      rows: MODULE_ORDER.map((id) => ({
        id,
        label: MODULES[id],
        cells: PLANS.map((plan) => ({
          planId: plan.id,
          text: included.get(plan.id)?.has(id) ? "Included" : "Not included",
        })),
      })),
    },
    {
      id: "usage",
      title: "Usage and terms",
      rows: [
        term("sms", "SMS / month", (plan) => (plan.usage ? count(plan.usage.smsPerMonth) : "Custom")),
        term("emails", "Emails / month", (plan) => (plan.usage ? count(plan.usage.emailsPerMonth) : "Custom")),
        term("tokens", "AI tokens / month", (plan) => (plan.usage ? count(plan.usage.tokensPerMonth) : "Custom")),
        term("tokens_day", "AI tokens / day", (plan) => (plan.usage ? count(plan.usage.tokensPerDay) : "Custom")),
        term("voice", "Voice minutes / month", (plan) => (plan.usage ? count(plan.usage.voiceMinutesPerMonth) : "Custom")),
        term("seats", "Seats", () => "Unlimited"),
        term("billing", "Billing", (plan) => (plan.id === "enterprise" ? "Custom agreement" : "Month to month")),
        term("export", "Data export", () => "One click"),
        term("entities", "Legal entities", (plan) => (plan.id === "enterprise" ? "Custom" : "1")),
        term("brands", "Registered texting brands", (plan) => (plan.id === "enterprise" ? "Custom" : "1")),
      ],
    },
  ];
}
