/** Column titles for the Companies CRM, and how a saved company becomes a row. */
export const COMPANY_COLUMNS = [
  "Company",
  "Industry",
  "Primary contact",
  "Email",
  "Phone",
  "City",
  "Stage",
  "Owner",
  "Deal value",
  "Last contacted",
] as const;

export type CompanyColumn = (typeof COMPANY_COLUMNS)[number];

export const BLANK_ROWS = 10;

export function blankRows(count: number = BLANK_ROWS): number[] {
  return Array.from({ length: count }, (_, index) => index);
}

export type CompanyDto = {
  id: string;
  name: string;
  industry: string;
  city: string;
  stage: string;
  deal_value: string | null;
  last_contacted_at: string | null;
  contact_name: string | null;
  email: string | null;
  phone: string | null;
};

const dash = "—";

function day(iso: string | null): string {
  if (!iso) return dash;
  const when = new Date(iso);
  return Number.isNaN(when.getTime()) ? dash : when.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

/** One saved company as one table row. Anything missing shows a dash. */
export function companyRow(company: CompanyDto): Record<CompanyColumn, string> {
  const value = company.deal_value ? Number(company.deal_value) : null;
  return {
    Company: company.name,
    Industry: company.industry || dash,
    "Primary contact": company.contact_name || dash,
    Email: company.email || dash,
    Phone: company.phone || dash,
    City: company.city || dash,
    Stage: company.stage || dash,
    Owner: dash,
    "Deal value": value === null || Number.isNaN(value) ? dash : `$${value.toLocaleString("en-US")}`,
    "Last contacted": day(company.last_contacted_at),
  };
}
