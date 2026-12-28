import { Hexagon } from "lucide-react";
import type { JourneyStep } from "../types";

const STEPS: Array<{ id: JourneyStep; label: string }> = [
  { id: "welcome", label: "Welcome" },
  { id: "business", label: "Company" },
  { id: "choice", label: "First job" },
  { id: "preview", label: "Review" },
];

export const primaryButton =
  "inline-flex min-h-12 items-center justify-center rounded-full bg-accent-strong px-6 text-base font-medium text-white disabled:opacity-60";

export const quietButton =
  "inline-flex min-h-12 items-center justify-center rounded-full border border-line px-6 text-base disabled:opacity-60";

export function SetupFrame({
  step,
  showSkip,
  pending,
  onSkip,
  children,
}: {
  step: JourneyStep | "recap";
  showSkip: boolean;
  pending: boolean;
  onSkip: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-[60] overflow-y-auto bg-paper text-ink">
      <div className="mx-auto flex min-h-dvh w-full max-w-3xl flex-col px-5 py-6 sm:px-8 sm:py-10 lg:max-w-5xl lg:px-10 lg:py-12">
        <header className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-2xl bg-accent-strong text-white">
              <Hexagon size={16} strokeWidth={2.4} aria-hidden />
            </span>
            <span className="display text-lg tracking-tight">North Crest</span>
          </div>
          {showSkip ? (
            <button type="button" onClick={onSkip} disabled={pending} className="min-h-11 rounded-full px-3 text-sm text-muted">
              Skip for now
            </button>
          ) : (
            <span />
          )}
        </header>
        {step === "done" || step === "recap" ? null : <Progress current={step} />}
        <div className="flex flex-1 flex-col justify-center py-8">{children}</div>
      </div>
    </div>
  );
}

function Progress({ current }: { current: JourneyStep }) {
  const index = STEPS.findIndex((item) => item.id === current);
  return (
    <ol className="mt-8 flex gap-2" aria-label="Setup progress">
      {STEPS.map((item, itemIndex) => {
        const active = itemIndex === index;
        const done = itemIndex < index;
        return (
          <li key={item.id} className="min-w-0 flex-1">
            <p className={`truncate text-xs ${active ? "font-medium text-ink" : "text-muted"}`}>{item.label}</p>
            <span className={`mt-2 block h-1 rounded-full ${active || done ? "bg-ink" : "bg-line"}`} />
          </li>
        );
      })}
    </ol>
  );
}

export function SetupError({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="mt-4 rounded-2xl border border-line glass-card px-4 py-3 text-sm">
      {message}
    </p>
  );
}
