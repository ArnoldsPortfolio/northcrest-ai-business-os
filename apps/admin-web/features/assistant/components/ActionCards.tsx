"use client";

import Link from "next/link";
import type { ProposedAction } from "../types";

const STATUS_LABEL: Record<ProposedAction["status"], string> = {
  proposed: "Needs your OK",
  done: "Done",
  failed: "Not done",
  cancelled: "Cancelled",
  expired: "Expired",
};

/** Things the assistant wants to do. Nothing happens until the owner taps Confirm. Finished ones become a receipt table. */
export function ActionCards({
  actions,
  busy,
  onConfirm,
  onCancel,
  onConfirmAll,
  narrow = false,
}: {
  actions: ProposedAction[];
  busy: boolean;
  onConfirm: (id: string) => void;
  onCancel: (id: string) => void;
  onConfirmAll: () => void;
  /** One card per row, for a narrow side panel. */
  narrow?: boolean;
}) {
  if (actions.length === 0) return null;
  const waiting = actions.filter((action) => action.status === "proposed");
  const finished = actions.filter((action) => action.status !== "proposed");
  return (
    <section aria-label="Actions to confirm" className="space-y-3">
      {waiting.length > 1 ? (
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm text-muted">{waiting.length} actions are ready. Nothing runs until you confirm.</p>
          <button
            type="button"
            disabled={busy}
            onClick={onConfirmAll}
            className="shrink-0 rounded-full bg-accent-strong px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Confirm all
          </button>
        </div>
      ) : null}
      <div className={narrow ? "grid grid-cols-1 gap-3" : "grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"}>
        {waiting.map((action) => (
          <article key={action.id} className="glass-tile flex flex-col justify-between gap-4 rounded-3xl p-5">
            <div className="space-y-2">
              <p className="text-xs uppercase tracking-wide text-muted">{STATUS_LABEL[action.status]}</p>
              <h3 className="text-base font-medium leading-snug text-ink">{action.summary}</h3>
              <dl className="space-y-1 text-sm">
                {Object.entries(action.details).map(([label, value]) => (
                  <div key={label} className="flex gap-2">
                    <dt className="shrink-0 text-muted">{label}</dt>
                    <dd className="min-w-0 break-words text-ink">{value}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => onConfirm(action.id)}
                className="rounded-full bg-accent-strong px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                Confirm
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => onCancel(action.id)}
                className="rounded-full border border-ink/15 px-4 py-2 text-sm text-ink disabled:opacity-50"
              >
                Cancel
              </button>
            </div>
          </article>
        ))}
      </div>
      {finished.length > 0 ? (
        <div className="glass-tile overflow-x-auto rounded-3xl p-4">
          <table className="w-full text-left text-sm">
            <caption className="pb-2 text-left text-xs uppercase tracking-wide text-muted">What happened</caption>
            <thead>
              <tr className="text-muted">
                <th className="pb-2 pr-4 font-normal">Action</th>
                <th className="pb-2 pr-4 font-normal">Result</th>
                <th className="pb-2 font-normal">Note</th>
              </tr>
            </thead>
            <tbody>
              {finished.map((action) => (
                <tr key={action.id} className="border-t border-ink/10 align-top">
                  <td className="py-2 pr-4 text-ink">{action.summary}</td>
                  <td className="py-2 pr-4 text-ink">{STATUS_LABEL[action.status]}</td>
                  <td className="py-2 text-muted">
                    {action.note}
                    {action.href ? (
                      <>
                        {" "}
                        <Link href={action.href} className="text-ink underline">
                          Open
                        </Link>
                      </>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
