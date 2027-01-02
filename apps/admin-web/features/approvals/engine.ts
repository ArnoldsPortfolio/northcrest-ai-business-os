/** View helpers for the domain workflows (lead response and the rest): what is waiting on a person, and what ran. */

export type EngineApproval = {
  id: string;
  run_id: string;
  step_key: string;
  workflow_key: string;
  expires_at: string;
  approvers: string[];
  can_answer: boolean;
  payload_hash: string;
  payload: Record<string, unknown>;
};

export type EngineTask = {
  id: string;
  title: string;
  assigned_role: string;
  sla_due_at: string | null;
  escalation_level: number;
  run_id: string;
  step_key: string;
  context: Record<string, unknown>;
};

export type EngineRun = {
  id: string;
  workflow_key: string;
  status: string;
  customer: string;
  channel: string;
  dry_run: boolean;
  error: string;
  created_at: string;
};

const WORKFLOWS: Record<string, string> = {
  lead_response: "Lead response",
  book_and_triage: "Booking",
  dispatch_and_schedule: "Dispatch",
  job_execution: "Job work",
  estimate_and_pricing: "Estimates",
  invoice_to_cash: "Invoices and payments",
  recurring_revenue_and_reputation: "Plans and reviews",
  cash_inventory_compliance: "Cash, stock and licenses",
};

const GATES: Record<string, string> = {
  referral_gate: "Send a referral to a named partner",
  draft_gate: "Send a reply that a person drafted",
  block_gate: "Block this number",
  cancel_fee_gate: "Charge a late-cancel or no-show fee",
  batch_gate: "Approve a batch (visits or charges)",
  surcharge_gate: "Book an after-hours slot with a surcharge",
  bump_gate: "Bump a booked visit for a same-day job",
  fee_gate: "Change the trip or diagnostic fee",
  scope_gate: "Take a commercial booking",
  permit_gate: "Book a job that needs a permit",
  booking_gate: "Review this booking before it is final",
  surge_gate: "Move low-priority visits because the day is full",
  displace_gate: "Bump a lower-priority visit for an emergency",
  overtime_gate: "Assign a job that runs into overtime",
  callout_gate: "Move a technician's jobs to others",
  overrun_gate: "Move later visits because a job ran long",
  trip_fee_gate: "Charge a trip fee",
  decline_gate: "Send the customer a follow-up after a declined repair",
  part_gate: "Tell the customer a part is unavailable",
  callback_gate: "Bill a callback visit",
  merge_gate: "Merge duplicate equipment records",
  change_gate: "Approve a change order",
  substitution_gate: "Use a substitute part",
  warranty_gate: "Submit a warranty claim",
  send_gate: "Send a large estimate",
  discount_gate: "Send an estimate with a discount",
  margin_gate: "Send an estimate below the margin floor",
  financing_gate: "Offer financing on an estimate",
  custom_gate: "Send an estimate with custom line items",
  validity_gate: "Keep an estimate open longer than usual",
  discount_request_gate: "Give the customer a discount",
  revise_gate: "Send a revised estimate",
  requote_gate: "Requote after a cost change",
  refund_gate: "Refund a payment or deposit",
  pricebook_gate: "Change the price book",
  diff_gate: "Send an invoice that differs from the estimate",
  latefee_gate: "Add a late fee",
  escalate_gate: "Escalate a late invoice",
  edit_gate: "Edit an invoice after it was sent",
  credit_gate: "Give a credit",
  writeoff_gate: "Write off a balance",
  plan_gate: "Set up a payment plan",
  vendor_gate: "Pay a vendor",
  chargeback_gate: "Respond to a chargeback",
};

const RUN_STATES: Record<string, { label: string; tone: "good" | "bad" | "wait" | "quiet" }> = {
  succeeded: { label: "Done", tone: "good" },
  failed: { label: "Failed", tone: "bad" },
  waiting: { label: "Waiting on a person", tone: "wait" },
  running: { label: "Running", tone: "quiet" },
  paused: { label: "Paused", tone: "quiet" },
};

function plain(key: string): string {
  const text = key
    .replace(/_gate$/, "")
    .replace(/_/g, " ")
    .trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "Approval";
}

export function workflowLabel(key: string): string {
  return WORKFLOWS[key] ?? plain(key);
}

export function gateLabel(step: string): string {
  return GATES[step] ?? plain(step);
}

export function runState(status: string): { label: string; tone: "good" | "bad" | "wait" | "quiet" } {
  return RUN_STATES[status] ?? { label: plain(status), tone: "quiet" };
}

/** The role that has to answer, in the words a person would use. */
export function approverLabel(approvers: string[]): string {
  const names = approvers.map((role) => (role === "admin" ? "an admin" : role === "owner" ? "the owner" : `a ${role}`));
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} or ${names[names.length - 1]}` : (names[0] ?? "the owner");
}

/** Whole hours left before a gate expires, never negative. An expired gate counts as a no. */
export function hoursLeft(expiresAt: string, now: Date = new Date()): number | null {
  const end = new Date(expiresAt).getTime();
  if (Number.isNaN(end)) return null;
  return Math.max(Math.ceil((end - now.getTime()) / 3_600_000), 0);
}

/** What the person is being asked about, from the run's own fields only. */
export function approvalDetails(payload: Record<string, unknown>): Array<[string, string]> {
  const pick: Array<[string, string]> = [
    ["name", "Customer"],
    ["phone", "Phone"],
    ["service", "Service"],
    ["address", "Address"],
    ["day", "Day"],
    ["job_id", "Job"],
    ["message", "Message"],
    ["draft_message", "Draft"],
  ];
  return pick.flatMap(([key, label]) =>
    typeof payload[key] === "string" && payload[key] ? [[label, String(payload[key])] as [string, string]] : [],
  );
}
