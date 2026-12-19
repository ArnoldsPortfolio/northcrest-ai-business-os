"use client";

import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useMemo, useState } from "react";
import { buttonLabel, quickRun } from "../actions";
import { dueText, shortDate, usd } from "../format";
import { PAYABLE_FILTERS, type SortDir, type SortKey, matchesPayable, sortPayables } from "../lists";
import type { BillingPort } from "../ports";
import type { Payable, PayableFilter } from "../types";
import { ListToolbar } from "./ListToolbar";
import { ErrorLine, FlagBadges, PayableBadge, readError } from "./bits";

export function PayablesTable({
  rows,
  today,
  filter,
  onFilter,
  port,
  onOpen,
  onDone,
  onNew,
}: {
  rows: Payable[];
  today: string;
  filter: PayableFilter;
  onFilter: (filter: PayableFilter) => void;
  port: BillingPort;
  onOpen: (id: string) => void;
  onDone: (message: string) => void;
  onNew: () => void;
}) {
  const [supplier, setSupplier] = useState("");
  const [sort, setSort] = useState<SortKey>("due");
  const [dir, setDir] = useState<SortDir>("asc");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const counts = useMemo(
    () => Object.fromEntries(PAYABLE_FILTERS.map((item) => [item.id, rows.filter((row) => matchesPayable(row, item.id)).length])),
    [rows],
  );
  const names = useMemo(() => [...new Set(rows.map((row) => row.supplier).filter(Boolean))].sort(), [rows]);
  const shown = useMemo(
    () =>
      sortPayables(
        rows.filter((row) => matchesPayable(row, filter) && (!supplier || row.supplier === supplier)),
        sort,
        dir,
      ),
    [rows, filter, supplier, sort, dir],
  );

  async function act(row: Payable) {
    const run = quickRun(port, "supplier", row.id, row.nextAction);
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
    <section aria-label="Supplier invoices">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-sm font-medium">Supplier invoices</h2>
        <Button type="button" size="sm" onClick={onNew}>
          Add supplier invoice
        </Button>
      </div>
      <ListToolbar
        filters={PAYABLE_FILTERS}
        filter={filter}
        counts={counts}
        onFilter={onFilter}
        nameLabel="Supplier"
        names={names}
        name={supplier}
        onName={setSupplier}
        sort={sort}
        dir={dir}
        onSort={(key, next) => {
          setSort(key);
          setDir(next);
        }}
      />
      <ErrorLine text={error} />
      {shown.length === 0 ? (
        <EmptyState title="No supplier invoices match" hint="Try another status, or add one with the button above." />
      ) : (
        <ul className="divide-y divide-line rounded-2xl border border-line">
          {shown.map((row) => (
            <li
              key={row.id}
              className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 px-4 py-3 lg:grid-cols-[minmax(0,2fr)_9rem_8rem_9rem_minmax(0,1.2fr)_auto]"
            >
              <button type="button" onClick={() => onOpen(row.id)} className="min-w-0 text-left">
                <span className="block truncate text-sm font-medium">{row.supplier || "No supplier"}</span>
                <span className="block truncate text-xs text-muted">
                  {row.number || "No number"}
                  {row.matchedTo ? ` · ${row.matchedTo}` : ""}
                </span>
              </button>
              <span className="col-start-1 row-start-2 lg:col-auto lg:row-auto">
                <PayableBadge state={row.state} />
              </span>
              <span className="col-start-2 row-start-1 text-right text-sm tabular-nums lg:col-auto lg:row-auto lg:text-left">
                {usd(row.amount)}
              </span>
              <span className="col-start-2 row-start-2 text-right text-xs lg:col-auto lg:row-auto lg:text-left">
                {row.state === "paid" ? (
                  <span className="text-muted">Paid {shortDate(row.paidOn)}</span>
                ) : (
                  dueText(row.scheduledFor ?? row.dueOn, today, row.daysOverdue)
                )}
              </span>
              <span className="col-span-2 row-start-3 flex flex-wrap items-center gap-2 text-xs text-muted lg:col-span-1 lg:row-auto">
                <span>
                  {row.approval === "approved"
                    ? "Approved"
                    : row.approval === "waiting"
                      ? `Waiting on ${row.approver || "approver"}`
                      : "No approval yet"}
                </span>
                <FlagBadges flags={row.flags} />
              </span>
              <Button
                type="button"
                size="sm"
                className="col-span-2 row-start-4 mt-1 min-h-11 w-full justify-self-end sm:w-auto lg:col-span-1 lg:row-auto lg:mt-0 lg:min-h-0 lg:w-auto"
                variant={row.nextAction.key === "none" ? "ghost" : "default"}
                disabled={busy === row.id || row.nextAction.key === "none"}
                onClick={() => act(row)}
              >
                {busy === row.id ? "Working" : buttonLabel(row.nextAction)}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
