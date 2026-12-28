"use client";

import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useState } from "react";
import { buttonLabel, quickRun } from "../actions";
import { shortDate, usd } from "../format";
import type { BillingPort } from "../ports";
import type { FocusItem } from "../types";
import { ErrorLine, readError } from "./bits";

export function FocusList({
  items,
  port,
  onOpen,
  onDone,
}: {
  items: FocusItem[];
  port: BillingPort;
  onOpen: (kind: "customer" | "supplier", id: string) => void;
  onDone: (message: string) => void;
}) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function act(item: FocusItem) {
    const run = quickRun(port, item.kind, item.id, item.nextAction);
    if (!run) return onOpen(item.kind, item.id);
    setBusy(item.id);
    setError("");
    try {
      onDone((await run()).message);
    } catch (caught) {
      setError(readError(caught));
    } finally {
      setBusy("");
    }
  }

  if (items.length === 0)
    return <EmptyState title="Nothing needs you right now" hint="Overdue, blocked and flagged invoices show up here with the next step." />;
  return (
    <section aria-label="Do next">
      <ErrorLine text={error} />
      <ul className="divide-y divide-line rounded-2xl border border-line">
        {items.map((item) => (
          <li key={`${item.kind}-${item.id}`} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
            <button type="button" onClick={() => onOpen(item.kind, item.id)} className="min-w-0 flex-1 text-left">
              <span className="block truncate text-sm font-medium">
                {item.who}
                <span className="block text-xs font-normal text-muted sm:ml-2 sm:inline">
                  {item.kind === "customer" ? "Customer" : "Supplier"} {item.number}
                </span>
              </span>
              <span className="line-clamp-2 block text-xs text-muted md:truncate">
                {item.why} · {item.dueOn ? `due ${shortDate(item.dueOn)}` : "no due date"} · owner {item.owner}
              </span>
            </button>
            <span className="text-sm font-medium tabular-nums">{usd(item.amount)}</span>
            <Button type="button" size="sm" variant="outline" disabled={busy === item.id} onClick={() => act(item)}>
              {busy === item.id ? "Working" : buttonLabel(item.nextAction)}
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
