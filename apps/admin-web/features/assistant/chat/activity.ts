/** What the agent is doing right now, built only from states the app really knows about.
 *  The live chat has no tool events yet, so no tool or search step is ever invented here. */

export type ActivityState = "pending" | "active" | "done" | "failed";
export type ActivityStep = { id: string; label: string; state: ActivityState };

export type TurnSignals = {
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
  const failedAt = (id: "thinking" | "writing"): ActivityState =>
    signals.failed && !signals.sending ? "failed" : id === "thinking" && writing ? "done" : "active";
  return [
    { id: "received", label: "Message received", state: "done" },
    { id: "thinking", label: "Thinking", state: writing ? "done" : failedAt("thinking") },
    { id: "writing", label: "Writing the reply", state: writing ? failedAt("writing") : "pending" },
  ];
}

export function currentStep(steps: ActivityStep[]): ActivityStep | null {
  return steps.find((step) => step.state === "active" || step.state === "failed") ?? null;
}
