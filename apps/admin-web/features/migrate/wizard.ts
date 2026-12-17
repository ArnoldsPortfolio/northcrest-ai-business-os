/** Pure helpers for the 3-step import wizard. */

export type Target = "leads" | "appointments";

export type Source = { id: string; name: string; group: "crm" | "file" | "other"; how: string };

const EXPORT = "Open {name}, go to your contacts or clients list, and choose Export. Pick CSV or Excel, then come back here.";

export const SOURCES: readonly Source[] = [
  {
    id: "excel",
    name: "Excel",
    group: "file",
    how: "Save your workbook and drop it in. Every sheet is read, so leads and visits can live in one file.",
  },
  {
    id: "sheets",
    name: "Google Sheets",
    group: "file",
    how: "In Google Sheets choose File, Download, then Microsoft Excel (.xlsx) or CSV. Drop the file in.",
  },
  { id: "csv", name: "CSV file", group: "file", how: "Drop in any .csv file. Commas, tabs and semicolons all work." },
  ...["HubSpot", "Salesforce", "Close", "Pipedrive", "Zoho CRM", "Jobber", "Housecall Pro", "ServiceTitan", "QuickBooks"].map(
    (name): Source => ({ id: name.toLowerCase().replace(/\W+/g, "-"), name, group: "crm", how: EXPORT.replace("{name}", name) }),
  ),
  {
    id: "other",
    name: "Something else",
    group: "other",
    how: "Copy the rows from anywhere, including a web page or an old program, and paste them in. The first row should be the column names.",
  },
];

export const FIELD_LABELS: Record<Target, Record<string, string>> = {
  leads: {
    full_name: "Name",
    phone: "Phone",
    email: "Email",
    source: "Where it came from",
    campaign: "Campaign",
    problem: "Notes or problem",
    postal_code: "ZIP code",
    budget_amount: "Budget",
    external_id: "Their own ID",
    stage: "Stage",
    lost_reason: "Why it was lost",
    quote_total: "Deal amount",
  },
  appointments: {
    technician_name: "Technician",
    starts_at: "Starts",
    ends_at: "Ends",
    title: "Title",
    phone: "Customer phone",
    email: "Customer email",
    status: "Status",
  },
};

export const TARGET_WORDS: Record<Target, string> = { leads: "Leads and customers", appointments: "Visits" };

export type Summary = { rows: number; ready: number; needs_fix: number; new_people: number; existing_people: number; repeat_rows: number };

export type Check = {
  batch_id: string;
  summary: Summary;
  problems: { row: number; message: string }[];
  mapping: Record<string, string>;
};

export function describeSummary(summary: Summary, target: Target): string {
  if (summary.rows === 0) return "This sheet has no rows.";
  const parts = [`${summary.ready} of ${summary.rows} ready`];
  if (target === "leads") {
    if (summary.new_people) parts.push(`${summary.new_people} new ${summary.new_people === 1 ? "person" : "people"}`);
    if (summary.existing_people) parts.push(`${summary.existing_people} already in the app`);
    if (summary.repeat_rows) parts.push(`${summary.repeat_rows} repeat ${summary.repeat_rows === 1 ? "row" : "rows"} in the file`);
  }
  if (summary.needs_fix) parts.push(`${summary.needs_fix} skipped, need a fix`);
  return parts.join(" · ");
}

/** The mapping to send. An empty mapping would make the server guess again, so a placeholder keeps "bring in nothing" honest. */
export function mappingToSend(mapping: Record<string, string>): Record<string, string> {
  const kept = Object.fromEntries(Object.entries(mapping).filter(([, field]) => field));
  return Object.keys(kept).length > 0 ? kept : { _: "" };
}

export function totalReady(checks: (Check | undefined)[]): number {
  return checks.reduce((sum, check) => sum + (check?.summary.ready ?? 0), 0);
}

/** Pasted text becomes a file so it goes through the same checks as an upload. */
export function pasteToFile(text: string): File {
  return new File([text.trim()], "pasted.csv", { type: "text/csv" });
}

export function errorText(error: unknown): string {
  const text = error instanceof Error ? error.message : String(error ?? "");
  try {
    const detail = (JSON.parse(text) as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  } catch {
    // not JSON: fall through
  }
  return text || "That did not work. Try again.";
}
