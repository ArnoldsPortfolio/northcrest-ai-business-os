export type PillStatus = "running" | "waiting" | "error" | "idle";

export type RunSnapshot = {
  status: string;
  output?: { trace?: string[] };
  steps?: Array<{ node_key: string; status: string }>;
};

/** Green while a live run is on this step, amber when the run is waiting, red when it failed here. */
export function stepStatus(stepId: string, runs: RunSnapshot[], live: boolean): PillStatus {
  const latest = runs[0];
  if (!latest) return "idle";
  const trace = latest.output?.trace ?? [];
  const seen = trace.includes(stepId);
  const failedStep = (latest.steps ?? []).some((step) => step.node_key === stepId && step.status === "failed");
  if (latest.status === "failed" || latest.status === "dead_letter") {
    if (failedStep || trace.at(-1) === stepId) return "error";
  }
  if (latest.status === "waiting" && (seen || trace.at(-1) === stepId)) return "waiting";
  if (live && seen) return "running";
  return "idle";
}

export const PILL_LABEL: Record<PillStatus, string> = {
  running: "Running",
  waiting: "Waiting",
  error: "Error",
  idle: "Idle",
};
