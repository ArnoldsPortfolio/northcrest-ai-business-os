"use client";

import { useSession } from "@/features/shell/session-context";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { TOUR_KEY, clampStep, tourSteps } from "./tour";

/** A button that opens a short guided tour. Remembers that the tour was seen. */
export function GuidedTour() {
  const { session } = useSession();
  const steps = tourSteps(session.role);
  const [open, setOpen] = useState(false);
  const [index, setIndex] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) node.showModal();
    if (!open && node.open) node.close();
  }, [open]);

  function close() {
    try {
      localStorage.setItem(TOUR_KEY, "1");
    } catch {
      // Storage can be off. The tour still closes.
    }
    setOpen(false);
  }

  const step = steps[clampStep(index, steps.length)];
  return (
    <>
      <button
        type="button"
        onClick={() => {
          setIndex(0);
          setOpen(true);
        }}
        className="mx-auto block rounded-full border border-ink/25 px-4 py-1.5 text-sm font-medium text-ink hover:bg-ink/10"
      >
        Take a quick tour
      </button>
      <dialog
        ref={dialog}
        aria-labelledby="tour-title"
        onClose={() => setOpen(false)}
        className="w-[min(92vw,26rem)] rounded-3xl border border-ink/25 glass-card p-5 text-ink backdrop:bg-black/60"
      >
        {step ? (
          <div className="space-y-3">
            <p className="text-xs font-bold uppercase tracking-wide text-muted">
              Step {index + 1} of {steps.length}
            </p>
            <h2 id="tour-title" className="text-xl font-bold">
              {step.title}
            </h2>
            <p className="text-sm">{step.text}</p>
            <Link
              href={step.href}
              onClick={close}
              className="inline-block rounded-xl bg-accent-strong px-4 py-2 text-sm font-bold text-white"
            >
              {step.cta}
            </Link>
            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                className="text-sm underline disabled:opacity-40"
                disabled={index === 0}
                onClick={() => setIndex(clampStep(index - 1, steps.length))}
              >
                Back
              </button>
              {index < steps.length - 1 ? (
                <button
                  type="button"
                  className="rounded-xl border border-ink/25 px-4 py-1.5 text-sm font-bold"
                  onClick={() => setIndex(clampStep(index + 1, steps.length))}
                >
                  Next
                </button>
              ) : (
                <button type="button" className="rounded-xl border border-ink/25 px-4 py-1.5 text-sm font-bold" onClick={close}>
                  Done
                </button>
              )}
            </div>
            <button type="button" className="text-xs text-muted underline" onClick={close}>
              Close the tour
            </button>
          </div>
        ) : null}
      </dialog>
    </>
  );
}
