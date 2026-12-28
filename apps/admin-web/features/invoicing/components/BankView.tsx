"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useState } from "react";
import { money } from "../finance";
import { FIELD, shortDate } from "../format";
import type { BillingPort } from "../ports";
import type { BankBoard, BankImport, BankKind, BankLine } from "../types";
import { ErrorLine, useAction } from "./bits";

export type BankFilter = "unmatched" | "matched" | "ignored" | "all";
const FILTERS: { id: BankFilter; label: string }[] = [
  { id: "unmatched", label: "Needs review" },
  { id: "matched", label: "Matched" },
  { id: "ignored", label: "Ignored" },
  { id: "all", label: "All" },
];
const KIND: Record<BankKind, string> = { invoice: "Customer invoice", bill: "Supplier bill", expense: "Expense" };

export function BankView({
  board,
  filter,
  onFilter,
  port,
  onOpen,
  onDone,
}: {
  board: BankBoard;
  filter: BankFilter;
  onFilter: (filter: BankFilter) => void;
  port: BillingPort;
  onOpen: (kind: BankKind, id: string) => void;
  onDone: (message: string) => void;
}) {
  const counts = {
    unmatched: board.summary.unmatched,
    matched: board.summary.matched,
    ignored: board.summary.ignored,
    all: board.items.length,
  };
  const rows = filter === "all" ? board.items : board.items.filter((row) => row.status === filter);
  return (
    <div className="space-y-6">
      <Importer port={port} onDone={onDone} />
      <section aria-label="Bank lines">
        <h2 className="mb-1 text-sm font-medium">Bank lines</h2>
        <p className="mb-3 text-xs text-muted">
          A line is matched on its own only when exactly one open record has the same amount. Anything less certain waits here for you. A
          match links the line to the record as evidence; it does not mark an invoice paid.
        </p>
        <dl className="mb-3 grid grid-cols-3 gap-3">
          <Stat
            label="Needs review"
            value={String(board.summary.unmatched)}
            hint={`${money(board.summary.unmatchedIn)} in, ${money(board.summary.unmatchedOut)} out`}
            dashed
          />
          <Stat label="Matched" value={String(board.summary.matched)} hint="Linked to a record" />
          <Stat label="Ignored" value={String(board.summary.ignored)} hint="With a reason" />
        </dl>
        <div
          role="group"
          aria-label="Status"
          className="-mx-1 mb-3 flex gap-1.5 overflow-x-auto px-1 pb-1 md:flex-wrap md:overflow-visible"
        >
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={filter === item.id}
              onClick={() => onFilter(item.id)}
              className={`min-h-9 shrink-0 whitespace-nowrap rounded-full border px-3 text-xs ${filter === item.id ? "border-accent bg-accent-strong text-white" : "border-line text-muted hover:text-ink"}`}
            >
              {item.label} <span className="text-muted">{counts[item.id]}</span>
            </button>
          ))}
        </div>
        {rows.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-6 text-center text-sm text-muted">
            {filter === "unmatched" ? "Every line is matched or ignored." : "No bank lines here. Import a statement above."}
          </p>
        ) : (
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {rows.map((row) => (
              <Line key={row.id} row={row} port={port} onOpen={onOpen} onDone={onDone} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function Importer({ port, onDone }: { port: BillingPort; onDone: (message: string) => void }) {
  const { pending, error, run } = useAction();
  const [text, setText] = useState("");
  const [result, setResult] = useState<BankImport | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const done = await run(() => port.importBank(text));
    if (!done) return;
    setResult(done.result ?? null);
    setText("");
    onDone(done.message);
  }

  return (
    <section aria-label="Import a statement">
      <h2 className="mb-1 text-sm font-medium">Import a bank statement</h2>
      <p className="mb-2 text-xs text-muted">
        No bank is connected, so you bring the statement. Paste lines or choose a CSV file with a date, a description and an amount. Money
        out is negative. Lines already imported are skipped.
      </p>
      <form onSubmit={submit} className="space-y-2">
        <textarea
          className={FIELD}
          rows={4}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={"2026-12-10, ACH Cascade Supply, -640.00\n2026-12-11, Deposit Elena Marsh, 1250.00"}
          aria-label="Statement lines"
        />
        <div className="flex flex-wrap items-center gap-3">
          <input
            className="block max-w-full text-sm"
            type="file"
            accept=".csv,.txt,text/csv,text/plain"
            aria-label="Statement file"
            onChange={async (event) => setText((await event.target.files?.[0]?.text()) ?? text)}
          />
          <Button type="submit" size="sm" disabled={pending || !text.trim()}>
            Import and match
          </Button>
        </div>
      </form>
      <ErrorLine text={error} />
      {result ? (
        <div className="mt-2 rounded-2xl border border-line px-4 py-3 text-sm" role="status">
          <p>
            {result.added} line{result.added === 1 ? "" : "s"} added, {result.matched} matched, {result.added - result.matched} to review.
            {result.duplicates ? ` ${result.duplicates} already imported.` : ""}
          </p>
          {result.skipped.length ? (
            <ul className="mt-1 text-xs text-muted">
              {result.skipped.map((item, index) => (
                <li key={`${item.line}-${index}`}>
                  Skipped “{item.line}”: {item.reason}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

function Line({
  row,
  port,
  onOpen,
  onDone,
}: { row: BankLine; port: BillingPort; onOpen: (kind: BankKind, id: string) => void; onDone: (message: string) => void }) {
  const { pending, error, run } = useAction();
  const [pick, setPick] = useState("");
  const [why, setWhy] = useState("");
  const [ignoring, setIgnoring] = useState(false);

  async function act(task: () => Promise<{ message: string }>) {
    const done = await run(task);
    if (done) onDone(done.message);
  }

  return (
    <li className="space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium">{row.description}</span>
          <span className="block text-xs text-muted">{shortDate(row.postedOn)}</span>
        </span>
        <span className="text-sm font-semibold tabular-nums">{row.amount < 0 ? `−${money(-row.amount)}` : `+${money(row.amount)}`}</span>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <Badge tone={row.status === "matched" ? "good" : row.status === "ignored" ? "neutral" : "warn"}>
          {row.status === "matched" ? "Matched" : row.status === "ignored" ? "Ignored" : "Needs review"}
        </Badge>
        <span>{row.reason}</span>
      </div>
      {row.status === "matched" && row.matchKind && row.matchId ? (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="min-h-9 text-left text-sm underline-offset-2 hover:underline"
            onClick={() => onOpen(row.matchKind as BankKind, row.matchId as string)}
          >
            {KIND[row.matchKind]} · {row.matchLabel}
          </button>
          <Button type="button" size="sm" variant="outline" disabled={pending} onClick={() => act(() => port.unmatchBank(row.id))}>
            Unmatch
          </Button>
        </div>
      ) : null}
      {row.status === "ignored" ? (
        <Button type="button" size="sm" variant="outline" disabled={pending} onClick={() => act(() => port.unmatchBank(row.id))}>
          Bring back
        </Button>
      ) : null}
      {row.status === "unmatched" ? (
        <div className="space-y-2">
          <div className="flex flex-col gap-2 sm:flex-row">
            <label className="min-w-0 flex-1 text-xs text-muted">
              Match to
              <select className={FIELD} value={pick} onChange={(event) => setPick(event.target.value)}>
                <option value="">{row.options.length ? "Choose a record" : "No open record to match"}</option>
                {row.options.map((option) => (
                  <option key={`${option.kind}:${option.id}`} value={`${option.kind}:${option.id}`}>
                    {KIND[option.kind]} · {option.label} · {money(option.amount)}
                  </option>
                ))}
              </select>
            </label>
            <div className="flex gap-2 sm:items-end">
              <Button
                type="button"
                size="sm"
                className="min-h-11 flex-1 sm:flex-none lg:min-h-0"
                disabled={pending || !pick}
                onClick={() => {
                  const [kind, id] = pick.split(":");
                  void act(() => port.matchBank(row.id, kind as BankKind, id));
                }}
              >
                Match
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="min-h-11 flex-1 sm:flex-none lg:min-h-0"
                aria-expanded={ignoring}
                onClick={() => setIgnoring(!ignoring)}
              >
                Ignore
              </Button>
            </div>
          </div>
          {ignoring ? (
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                className={FIELD}
                value={why}
                onChange={(event) => setWhy(event.target.value)}
                placeholder="Why? For example: bank fee"
                aria-label="Why this line is ignored"
              />
              <Button type="button" size="sm" disabled={pending} onClick={() => act(() => port.ignoreBank(row.id, why))}>
                Ignore line
              </Button>
            </div>
          ) : null}
        </div>
      ) : null}
      <ErrorLine text={error} />
    </li>
  );
}

function Stat({ label, value, hint, dashed }: { label: string; value: string; hint: string; dashed?: boolean }) {
  return (
    <div className={`rounded-2xl p-3 ${dashed ? "border border-dashed border-ink" : "raised"}`}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-1 text-xl font-semibold tabular-nums">{value}</dd>
      <dd className="mt-0.5 text-xs text-muted">{hint}</dd>
    </div>
  );
}
