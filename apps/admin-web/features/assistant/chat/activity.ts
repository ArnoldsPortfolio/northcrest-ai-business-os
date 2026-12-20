/** What the agent is doing right now, built only from states the app really knows about.
 *  Lookup steps come from the server's own tool events. Nothing is invented here. */

export type ActivityState = "pending" | "active" | "done" | "failed";
export type ActivityStep = { id: string; label: string; state: ActivityState };

export type TurnSignals = {
  tools?: ActivityStep[];
  sending: boolean;
  hasText: boolean;
  waitingApproval: boolean;
  failed: boolean;
};

export function turnSteps(signals: TurnSignals): ActivityStep[] {
  if (!signals.sending && !signals.failed) {
    return signals.waitingApproval ? [{ id: "approval", label: "Waiting for your approval", state: "active" }] : [];
  }
  const writing = signals.hasText;
  const tools = signals.tools ?? [];
  const lookingUp = tools.some((tool) => tool.state === "active");
  const writingNext = writing || (tools.length > 0 && !lookingUp);
  const failedAt = (id: "thinking" | "writing"): ActivityState =>
    signals.failed && !signals.sending ? "failed" : id === "thinking" && writing ? "done" : "active";
  return [
    { id: "received", label: "Message received", state: "done" },
    { id: "thinking", label: "Thinking", state: writingNext || lookingUp ? "done" : failedAt("thinking") },
    ...tools,
    { id: "writing", label: "Writing the reply", state: writingNext ? failedAt("writing") : "pending" },
  ];
}

const CLEAN_LABEL = /^[A-Z][A-Za-z0-9 ,'-]{0,46}$/;

/** Drop raw model sentences so every step stays a short structured label. */
export function cleanStepLabel(label: string): string {
  const text = (label || "").trim();
  if (!text || text.length > 48 || /[.!?]/.test(text) || /\b(i will|i'll|let me)\b/i.test(text) || !CLEAN_LABEL.test(text)) {
    return "Working through the request";
  }
  return text;
}

/** Steps kept beside a finished reply so Show steps stays available after the turn ends. */
export function finishedSteps(tools: ActivityStep[]): ActivityStep[] {
  const ran = tools.length > 0 ? tools : [{ id: "reason", label: "Working through the request", state: "done" as const }];
  return [
    { id: "received", label: "Message received", state: "done" },
    { id: "thinking", label: "Thinking", state: "done" },
    ...ran.map((step) => ({
      ...step,
      label: cleanStepLabel(step.label),
      state: step.state === "active" ? ("done" as const) : step.state,
    })),
    { id: "writing", label: "Writing the reply", state: "done" },
  ];
}

export function currentStep(steps: ActivityStep[]): ActivityStep | null {
  return steps.find((step) => step.state === "active" || step.state === "failed") ?? steps[steps.length - 1] ?? null;
}
