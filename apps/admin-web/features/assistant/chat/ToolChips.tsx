import { Check, CircleAlert } from "lucide-react";
import type { ActivityStep } from "./activity";

/** The lookups the agent really ran for this answer. Quiet, so the answer stays the focus. */
export function ToolChips({ steps }: { steps: ActivityStep[] }) {
  if (steps.length === 0) return null;
  return (
    <ul aria-label="Lookups the agent ran" className="mb-2 flex flex-wrap gap-1.5">
      {steps.map((step) => (
        <li key={step.id} className="inline-flex items-center gap-1 rounded-full border border-ink/15 px-2.5 py-0.5 text-xs text-muted">
          {step.state === "failed" ? <CircleAlert size={12} aria-hidden /> : <Check size={12} aria-hidden />}
          {step.label}
        </li>
      ))}
    </ul>
  );
}
