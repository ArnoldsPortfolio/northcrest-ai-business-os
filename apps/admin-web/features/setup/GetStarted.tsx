"use client";

import { Card } from "@/components/ui/card";
import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import Link from "next/link";

export type Step = { id: string; label: string; why: string; href: string; done: boolean };
export type Progress = { steps: Step[]; done: number; total: number; next: string };

/** One next step at a time: the first open step is large, the rest are small. Hides once everything is done. */
export function GetStartedView({ progress }: { progress: Progress }) {
  if (progress.done >= progress.total) return null;
  const next = progress.steps.find((step) => step.id === progress.next);
  const percent = Math.round((progress.done / progress.total) * 100);
  return (
    <Card className="space-y-3" aria-label="Get started">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">Get started</h2>
        <p className="text-xs text-muted">
          {progress.done} of {progress.total} done
        </p>
      </div>
      <div
        className="h-1.5 w-full overflow-hidden rounded-full bg-ink/10"
        role="progressbar"
        tabIndex={0}
        aria-label="Setup progress"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="h-full rounded-full bg-accent-strong" style={{ width: `${percent}%` }} />
      </div>
      {next ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-ink/10 p-3">
          <div className="min-w-0">
            <p className="font-medium">{next.label}</p>
            <p className="text-sm text-muted">{next.why}</p>
          </div>
          <Link
            href={next.href}
            className="inline-flex min-h-10 items-center rounded-lg bg-accent-strong px-4 py-2 text-sm font-semibold text-white"
          >
            Do this next
          </Link>
        </div>
      ) : null}
      <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        {progress.steps.map((step) => (
          <li key={step.id} className={`inline-flex min-h-8 items-center ${step.done ? "text-muted line-through" : ""}`}>
            <span aria-hidden="true">{step.done ? "✓ " : "○ "}</span>
            {step.done ? (
              <span>{step.label}</span>
            ) : (
              <Link href={step.href} className="inline-flex min-h-10 items-center">
                {step.label}
              </Link>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function GetStarted() {
  const { session } = useSession();
  if (session.role !== "owner") return null;
  return <OwnerGetStarted />;
}

function OwnerGetStarted() {
  const progress = useResource<Progress>(() => api("/v1/setup/progress"), "setup-progress");
  if (progress.status !== "ready") return null;
  return <GetStartedView progress={progress.data} />;
}
