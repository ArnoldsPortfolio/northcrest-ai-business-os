"use client";

import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useMemo, useState } from "react";
import { buttonLabel, quickRun } from "../actions";
import { dueText, usd } from "../format";
import { RECEIVABLE_FILTERS, type SortDir, type SortKey, matchesReceivable, sortReceivables } from "../lists";
import type { BillingPort } from "../ports";
import type { Receivable, ReceivableFilter } from "../types";
import { ListToolbar } from "./ListToolbar";
import { ErrorLine, FlagBadges, ReceivableBadge, readError } from "./bits";

export function ReceivablesTable({
  rows,
  today,
  filter,
  onFilter,
  port,
  onOpen,
  onDone,
  onNew,
}: {
  rows: Receivable[];
  today: string;
  filter: ReceivableFilter;
  onFilter: (filter: ReceivableFilter) => void;
  port: BillingPort;
  onOpen: (id: string) => void;
  onDone: (message: string) => void;
  onNew: () => void;
}) {
  const [customer, setCustomer] = useState("");
  const [sort, setSort] = useState<SortKey>("due");
  const [dir, setDir] = useState<SortDir>("asc");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const counts = useMemo(
    () => Object.fromEntries(RECEIVABLE_FILTERS.map((item) => [item.id, rows.filter((row) => matchesReceivable(row, item.id)).length])),
    [rows],
  );
  const names = useMemo(() => [...new Set(rows.map((row) => row.customer).filter(Boolean))].sort(), [rows]);
  const shown = useMemo(
    () =>
      sortReceivables(
        rows.filter((row) => matchesReceivable(row, filter) && (!customer || row.customer === customer)),
        sort,
        dir,
      ),
    [rows, filter, customer, sort, dir],
  );

  async function act(row: Receivable) {
    const run = quickRun(port, "customer", row.id, row.nextAction);
    if (!run) return onOpen(row.id);
    setBusy(row.id);
    setError("");
    try {
      onDone((await run()).message);
    } catch (caught) {
      setError(readError(caught));
    } finally {
      setBusy("");
    }
  }

  return (
    <section aria-label="Customer invoices">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-sm font-medium">Customer invoices</h2>
        <Button type="button" size="sm" onClick={onNew}>
          New invoice
        </Button>
      </div>
      <ListToolbar
        filters={RECEIVABLE_FILTERS}
        filter={filter}
        counts={counts}
        onFilter={onFilter}
        nameLabel="Customer"
        names={names}
        name={customer}
        onName={setCustomer}
        sort={sort}
        dir={dir}
        onSort={(key, next) => {
          setSort(key);
          setDir(next);
        }}
      />
      <ErrorLine text={error} />
      {shown.length === 0 ? (
        <EmptyState title="No invoices match" hint="Try another status or clear the customer filter." />
      ) : (
        <ul className="divide-y divide-line rounded-2xl border border-line">
          {shown.map((row) => (
            <li
              key={row.id}
              className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 px-4 py-3 lg:grid-cols-[minmax(0,2fr)_9rem_8rem_9rem_minmax(0,1fr)_auto]"
            >
              <button type="button" onClick={() => onOpen(row.id)} className="min-w-0 text-left">
                <span className="block truncate text-sm font-medium">{row.customer || "No customer"}</span>
                <span className="block truncate text-xs text-muted">
                  {row.number} · {row.title}
                </span>
              </button>
              <span className="col-start-1 row-start-2 lg:col-auto lg:row-auto">
                <ReceivableBadge state={row.state} />
              </span>
              <span className="col-start-2 row-start-1 text-right text-sm tabular-nums lg:col-auto lg:row-auto lg:text-left">
                {usd(row.balance)}
                {row.paid > 0 && row.balance > 0 ? <span className="block text-xs text-muted">{usd(row.paid)} paid</span> : null}
              </span>
              <span className="col-start-2 row-start-2 text-right text-xs lg:col-auto lg:row-auto lg:text-left">
                {row.state === "paid" || row.state === "draft" ? (
                  <span className="text-muted">{row.dueOn ? `Due ${row.dueOn}` : "No due date"}</span>
                ) : (
                  dueText(row.dueOn, today, row.daysOverdue)
                )}
              </span>
              <span className="col-span-2 row-start-3 flex flex-wrap items-center gap-2 text-xs text-muted lg:col-span-1 lg:row-auto">
                <FlagBadges flags={row.flags} />
                <span>{row.owner || "Unassigned"}</span>
              </span>
              <Button
                type="button"
                size="sm"
                className="col-span-2 row-start-4 mt-1 min-h-11 w-full justify-self-end sm:w-auto lg:col-span-1 lg:row-auto lg:mt-0 lg:min-h-0 lg:w-auto"
                variant={row.nextAction.key === "wait" || row.nextAction.key === "none" ? "ghost" : "default"}
                disabled={busy === row.id || row.nextAction.key === "none"}
                onClick={() => act(row)}
              >
                {busy === row.id ? "Working" : row.nextAction.key === "wait" ? "View" : buttonLabel(row.nextAction)}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
