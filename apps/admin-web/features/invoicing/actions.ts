import type { BillingPort } from "./ports";
import type { NextAction } from "./types";

type Done = { message: string };

/**
 * One-click actions that need no extra input. Anything that needs a choice (an amount, a reason, a date)
 * returns null, and the row opens its detail panel instead.
 */
export function quickRun(port: BillingPort, kind: "customer" | "supplier", id: string, action: NextAction): (() => Promise<Done>) | null {
  if (kind === "customer") return action.key === "remind" ? () => port.remind(id) : null;
  if (action.key === "approve") return () => (action.label === "Send for approval" ? port.submit(id) : port.approve(id));
  if (action.key === "pay") return () => port.markPaid(id);
  return null;
}

export const ACTION_BUTTON: Record<string, string> = {
  send: "Send",
  remind: "Remind",
  payment: "Record payment",
  resolve: "Resolve",
  fix: "Fix",
  approve: "Approve",
  review: "Review",
  pay: "Mark paid",
  schedule: "Schedule",
  unblock: "Unblock",
};

export function buttonLabel(action: NextAction): string {
  if (action.key === "approve" && action.label === "Send for approval") return "Send for approval";
  return ACTION_BUTTON[action.key] ?? action.label;
}
