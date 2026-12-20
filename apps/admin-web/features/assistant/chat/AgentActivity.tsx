"use client";

import { Check, ChevronDown, CircleAlert, Hourglass } from "lucide-react";
import { useState } from "react";
import { ThinkingIndicator } from "./ThinkingIndicator";
import { type ActivityStep, currentStep } from "./activity";

/** A compact line for the step that is running now, with a small list of every step on request.
 *  Screen readers hear only when the step changes, never each streamed word.
 *  After the reply finishes, `persist` keeps the collapsible log on screen. */
export function AgentActivity({ steps, persist = false }: { steps: ActivityStep[]; persist?: boolean }) {
  const [open, setOpen] = useState(false);
  const now = currentStep(steps);
  if (steps.length === 0 || !now) return null;
  const finished = persist || steps.every((step) => step.state === "done" || step.state === "failed");
  return (
    <div className="text-sm text-muted" data-side="right">
      <div className="flex items-center gap-2">
        <output aria-live="polite" className="contents">
          {finished ? (
            <span className="inline-flex items-center gap-2 text-muted">
              <Check size={14} aria-hidden /> Steps
            </span>
          ) : now.state === "failed" ? (
            <span className="inline-flex items-center gap-2 text-muted">
              <CircleAlert size={14} aria-hidden /> {now.label} was interrupted
            </span>
          ) : now.id === "approval" ? (
            <span className="inline-flex items-center gap-2 text-muted">
              <Hourglass size={14} aria-hidden /> {now.label}
            </span>
          ) : (
            <ThinkingIndicator label={now.label} />
          )}
        </output>
        {steps.length > 1 || persist ? (
          <button
            type="button"
            aria-expanded={open}
            aria-label={open ? "Hide steps" : "Show steps"}
            onClick={() => setOpen(!open)}
            className="grid h-6 w-6 place-items-center rounded-full text-muted transition-colors hover:bg-ink/10"
          >
            <ChevronDown
              size={14}
              aria-hidden
              className={`transition-transform motion-reduce:transition-none ${open ? "rotate-180" : ""}`}
            />
          </button>
        ) : null}
      </div>
      {open ? (
        <ol className="mt-2 space-y-1 border-l border-ink/10 pl-3">
          {steps.map((step) => (
            <li key={step.id} className="flex items-center gap-2 text-muted">
              {step.state === "done" ? (
                <Check size={13} aria-hidden />
              ) : step.state === "failed" ? (
                <CircleAlert size={13} aria-hidden />
              ) : (
                <span className="h-[13px] w-[13px]" />
              )}
              <span className={step.state === "active" ? "text-ink" : "text-muted"}>{step.label}</span>
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}
