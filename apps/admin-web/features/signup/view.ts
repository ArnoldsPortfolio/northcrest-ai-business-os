/** The get-started form: what we ask, and plain checking before anything is sent. */

export type ApplicationFields = {
  company_name: string;
  contact_name: string;
  email: string;
  phone: string;
  industry: string;
  team_size: string;
  timezone: string;
  current_tools: string;
  wants: string;
  website: string;
};

export const blankApplication: ApplicationFields = {
  company_name: "",
  contact_name: "",
  email: "",
  phone: "",
  industry: "",
  team_size: "",
  timezone: "",
  current_tools: "",
  wants: "",
  website: "",
};

export const INDUSTRIES = ["Plumbing", "HVAC", "Electrical", "Roofing", "Landscaping", "Cleaning", "Remodeling", "Other home service"];
export const TEAM_SIZES = ["Just me", "2 to 5", "6 to 15", "16 to 50", "More than 50"];
export const WANTS = [
  "Answer calls and texts",
  "Track leads and follow up",
  "Send quotes and invoices",
  "Schedule jobs and crews",
  "Email marketing",
  "Move over from another system",
];

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** An empty string means the form is ready to send. */
export function applicationProblem(fields: ApplicationFields): string {
  if (!fields.company_name.trim()) return "Add your company name.";
  if (!fields.contact_name.trim()) return "Add your name.";
  if (!EMAIL.test(fields.email.trim())) return "Add an email address we can reach you at.";
  return "";
}

/** Pick or unpick one line in the "what do you want help with" list. The result is stored as one text field. */
export function toggleWant(current: string, want: string): string {
  const lines = current
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  return (lines.includes(want) ? lines.filter((line) => line !== want) : [...lines, want]).join("\n");
}

export function hasWant(current: string, want: string): boolean {
  return current.split("\n").some((line) => line.trim() === want);
}

export function friendlyApplyError(message: string): string {
  try {
    const parsed = JSON.parse(message) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // not JSON: fall through
  }
  return "That did not go through. Please try again in a moment.";
}

export const APPLICATION_STATUSES = ["new", "contacted", "approved", "declined"] as const;
export type ApplicationStatus = (typeof APPLICATION_STATUSES)[number];

export type ApplicationRow = {
  id: string;
  company_name: string;
  contact_name: string;
  email: string;
  phone: string;
  industry: string;
  team_size: string;
  timezone: string;
  current_tools: string;
  wants: string;
  status: ApplicationStatus;
  notes: string;
  tenant_id?: string | null;
  created_at: string;
};
