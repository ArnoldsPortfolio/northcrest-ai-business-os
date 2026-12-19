"use client";

import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useState } from "react";
import { FIELD, shortDate, usd } from "../format";
import type { BillingPort } from "../ports";
import type { ReviewItem } from "../types";
import { ErrorLine, useAction } from "./bits";

export function ReviewQueue({
  items,
  port,
  onOpen,
  onDone,
  onList,
}: {
  items: ReviewItem[];
  port: BillingPort;
  onOpen: (kind: "customer" | "supplier", id: string) => void;
  onDone: (message: string) => void;
  onList: (section: "customers" | "suppliers") => void;
}) {
  return (
    <section aria-label="Review queue">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-medium">Waiting for a person</h2>
          <p className="text-xs text-muted">
            Disputes, duplicates, mismatches, missing details and uncertain payment matches. Nothing here is resolved automatically.
          </p>
        </div>
        <div className="flex gap-2">
          <Button type="button" size="sm" variant="outline" onClick={() => onList("customers")}>
            Customer invoices
          </Button>
          <Button type="button" size="sm" variant="outline" onClick={() => onList("suppliers")}>
            Supplier invoices
          </Button>
        </div>
      </div>
      {items.length === 0 ? (
        <EmptyState title="The review queue is empty" hint="Anything uncertain will show up here with the reason." />
      ) : (
        <ul className="divide-y divide-line rounded-2xl border border-line">
          {items.map((item) => (
            <Row key={`${item.kind}-${item.id}-${item.reason}`} item={item} port={port} onOpen={onOpen} onDone={onDone} />
          ))}
        </ul>
      )}
    </section>
  );
}

function Row({
  item,
  port,
  onOpen,
  onDone,
}: {
  item: ReviewItem;
  port: BillingPort;
  onOpen: (kind: "customer" | "supplier", id: string) => void;
  onDone: (message: string) => void;
}) {
  return (
    <li className="space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium">
            {item.label}
            <span className="ml-2 text-xs font-normal text-muted">
              {item.who} {item.number}
            </span>
          </p>
          <p className="text-xs text-muted">{item.detail}</p>
          <p className="text-xs text-muted">Owner: {item.owner}</p>
        </div>
        <span className="text-sm tabular-nums">{usd(item.amount)}</span>
        {item.kind !== "payment" ? (
          <Button type="button" size="sm" onClick={() => onOpen(item.kind as "customer" | "supplier", item.id)}>
            Review
          </Button>
        ) : null}
      </div>
      {item.kind === "payment" && item.suggestion ? <PaymentMatch item={item} port={port} onDone={onDone} /> : null}
    </li>
  );
}

function PaymentMatch({ item, port, onDone }: { item: ReviewItem; port: BillingPort; onDone: (message: string) => void }) {
  const suggestion = item.suggestion;
  const { pending, error, run } = useAction();
  const [picked, setPicked] = useState(suggestion?.verdict === "confident" ? suggestion.matches[0].invoiceId : "");
  if (!suggestion) return null;
  const chosen = suggestion.open.find((option) => option.invoiceId === picked);
  return (
    <div className="rounded-2xl border border-dashed border-ink/40 p-3">
      <p className="text-xs text-muted">
        Received {shortDate(suggestion.receivedOn)} ·{" "}
        {suggestion.verdict === "confident"
          ? "Suggested match"
          : suggestion.verdict === "ambiguous"
            ? "More than one possible match"
            : "No exact match"}
      </p>
      <div className="mt-1 flex flex-wrap items-end gap-2">
        <label className="min-w-0 flex-1 text-xs text-muted">
          Apply to
          <select className={FIELD} value={picked} onChange={(event) => setPicked(event.target.value)}>
            <option value="">Choose an invoice</option>
            {suggestion.open.map((option) => (
              <option key={option.invoiceId} value={option.invoiceId}>
                {option.customer} · {option.number} · {usd(option.balance)} owed
              </option>
            ))}
          </select>
        </label>
        <Button
          type="button"
          size="sm"
          disabled={pending || !picked}
          onClick={() => run(() => port.reconcile(item.id, picked)).then((r) => r && onDone(r.message))}
        >
          {pending ? "Applying" : "Confirm match"}
        </Button>
      </div>
      {chosen ? (
        <p className="mt-1 text-xs text-muted">
          Why: payment {usd(item.amount)} {chosen.balance === item.amount ? "equals" : "does not equal"} the {usd(chosen.balance)} still
          owed on {chosen.number}.
        </p>
      ) : null}
      <ErrorLine text={error} />
    </div>
  );
}
