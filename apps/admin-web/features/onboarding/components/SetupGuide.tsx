"use client";

import { useSession } from "@/features/shell/session-context";
import Link from "next/link";
import { type SetupGuide as Guide, stepStateLabel, visibleGuide } from "../guide-view";

export function SetupGuide({ guide }: { guide: Guide | null }) {
  const { session } = useSession();
  if (!guide) return null;
  const steps = visibleGuide(guide.steps, session.role);
  return (
    <section className="mt-10 max-w-xl" aria-label="Setup checklist">
      <h2 className="display text-2xl tracking-tight">Setup checklist</h2>
      <p className="mt-2 text-sm text-muted">Each step opens the screen that finishes it.</p>
      <ol className="mt-4 space-y-2">
        {steps.map((step) => (
          <li key={step.id} className="rounded-2xl border border-line bg-[var(--card)] px-4 py-3">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-sm font-medium">{step.label}</p>
                <p className="mt-1 text-sm text-muted">{step.detail}</p>
              </div>
              <span className="shrink-0 rounded-full border border-line px-2 py-0.5 text-xs">{stepStateLabel(step.state)}</span>
            </div>
            <Link href={step.href} className="mt-3 inline-flex min-h-11 items-center text-sm font-medium underline">
              {step.action}
            </Link>
          </li>
        ))}
      </ol>
      {guide.note ? <p className="mt-4 text-sm text-muted">{guide.note}</p> : null}
    </section>
  );
}
