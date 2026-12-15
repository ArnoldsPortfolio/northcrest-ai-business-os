/** Who may change the canvas, and how a run status is drawn. */

export type StepVisual = "idle" | "running" | "done" | "failed" | "waiting";

export function canEditCanvas(role: string): boolean {
  return role === "platform_admin";
}

export function visualFor(status: string | undefined): StepVisual {
  if (status === "running") return "running";
  if (status === "succeeded") return "done";
  if (status === "failed" || status === "dead_letter") return "failed";
  if (status === "waiting") return "waiting";
  return "idle";
}

export function motionClass(visual: StepVisual, reduced: boolean): string {
  if (visual !== "running") return visual === "idle" ? "" : `step-${visual}`;
  if (reduced) return "step-running step-running-still";
  return "step-running";
}
