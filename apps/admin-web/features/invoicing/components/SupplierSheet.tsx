"use client";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { useCallback, useEffect, useState } from "react";
import { CATEGORIES } from "../finance";
import { FIELD, dueText, shortDate, usd } from "../format";
import type { BillingPort } from "../ports";
import type { PayableDetail, PayableResult } from "../types";
import { Timeline } from "./Timeline";
import { Collapse, ErrorLine, FlagBadges, PayableBadge, useAction } from "./bits";

const SOURCE: Record<string, string> = { upload: "Read from an uploaded invoice", email: "Received by email", manual: "Entered by hand" };

export function SupplierSheet({
  id,
  port,
  today,
  onClose,
  onChanged,
}: {
  id: string | null;
  port: BillingPort;
  today: string;
  onClose: () => void;
  onChanged: (message: string) => void;
}) {
  const [detail, setDetail] = useState<PayableDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [flash, setFlash] = useState("");

  useEffect(() => {
    setDetail(null);
    setFailed(false);
    setFlash("");
    if (!id) return;
    port
      .payable(id)
      .then(setDetail)
      .catch(() => setFailed(true));
  }, [id, port]);

  const apply = useCallback(
    (result: PayableResult) => {
      setDetail(result.invoice);
      setFlash(result.message);
      onChanged(result.message);
    },
    [onChanged],
  );

  return (
    <Sheet open={!!id} onOpenChange={(open) => (open ? null : onClose())}>
      {id ? (
        <SheetContent
          title={detail ? `${detail.supplier || "Supplier"} · ${detail.number || "no number"}` : "Supplier invoice"}
          overlay={false}
          className="max-w-lg"
        >
          {failed ? <p className="text-sm">This invoice could not load.</p> : null}
          {flash ? (
            <p role="status" className="mb-3 rounded-2xl border border-line bg-ink/5 px-3 py-2 text-sm">
              {flash}
            </p>
          ) : null}
          {detail ? (
            <Body detail={detail} port={port} today={today} apply={apply} />
          ) : failed ? null : (
            <p className="text-sm text-muted">Loading</p>
          )}
        </SheetContent>
      ) : null}
    </Sheet>
  );
}

function Body({
  detail,
  port,
  today,
  apply,
}: { detail: PayableDetail; port: BillingPort; today: string; apply: (r: PayableResult) => void }) {
  const open = detail.state !== "paid";
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <PayableBadge state={detail.state} />
        <FlagBadges flags={detail.flags} />
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <Fact label="Amount" value={usd(detail.amount)} big />
        <Fact label="Due" value={detail.dueOn ? `${detail.dueOn} · ${dueText(detail.dueOn, today, detail.daysOverdue)}` : "No due date"} />
        <Fact
          label="Approval"
          value={
            detail.approval === "approved" ? "Approved" : detail.approval === "waiting" ? `Waiting on ${detail.approver}` : "Not requested"
          }
        />
        <Fact
          label="Payment"
          value={
            detail.paidOn
              ? `Paid ${shortDate(detail.paidOn)}`
              : detail.scheduledFor
                ? `Scheduled ${shortDate(detail.scheduledFor)}`
                : "Not scheduled"
          }
        />
        <Fact label="Matched to" value={detail.matchedTo || (detail.poNumber ? `${detail.poNumber} (not found)` : "Nothing yet")} />
        <Fact label="Source" value={SOURCE[detail.source] ?? detail.source} />
      </dl>
      {detail.blockReason ? (
        <p className="rounded-2xl border border-dashed border-ink/50 px-3 py-2 text-sm">Blocked: {detail.blockReason}</p>
      ) : null}
      <Review detail={detail} port={port} apply={apply} />
      <Primary detail={detail} port={port} apply={apply} />
      {open ? <MatchBox detail={detail} port={port} apply={apply} /> : null}
      <CategoryBox detail={detail} port={port} apply={apply} />
      {open ? <TermsBox detail={detail} port={port} apply={apply} /> : null}
      {open ? <EditBox detail={detail} port={port} apply={apply} /> : null}
      {open && detail.state !== "blocked" ? <BlockBox detail={detail} port={port} apply={apply} /> : null}
      <Timeline events={detail.events} />
    </div>
  );
}

function Fact({ label, value, big }: { label: string; value: string; big?: boolean }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className={big ? "display text-xl" : ""}>{value}</dd>
    </div>
  );
}

function Review({ detail, port, apply }: { detail: PayableDetail; port: BillingPort; apply: (r: PayableResult) => void }) {
  const { pending, error, run } = useAction();
  const [notes, setNotes] = useState<Record<string, string>>({});
  const review = detail.flags.filter((flag) => flag.key === "duplicate" || flag.key === "mismatch");
  if (review.length === 0 && !detail.flags.some((flag) => flag.key === "missing_info")) return null;
  return (
    <div className="space-y-3 rounded-2xl border border-line p-3">
      <h3 className="text-sm font-medium">Needs a person to review</h3>
      {detail.flags
        .filter((flag) => flag.key === "duplicate" || flag.key === "mismatch" || flag.key === "missing_info")
        .map((flag) => (
          <div key={flag.key} className="space-y-1">
            <p className="text-sm">
              <span className="font-medium">{flag.label}.</span> {flag.detail}
            </p>
            {flag.key === "missing_info" ? (
              <p className="text-xs text-muted">Fill these in under Edit details. They cannot be dismissed.</p>
            ) : (
              <>
                <label className="block text-xs text-muted">
                  Your decision (kept in the history)
                  <input
                    className={FIELD}
                    value={notes[flag.key] ?? ""}
                    onChange={(event) => setNotes({ ...notes, [flag.key]: event.target.value })}
                    placeholder={flag.key === "duplicate" ? "For example: a different shipment" : "For example: freight was added"}
                  />
                </label>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={pending}
                  onClick={() =>
                    run(() => port.reviewFlag(detail.id, flag.key as "duplicate" | "mismatch", notes[flag.key] ?? "")).then(
                      (r) => r && apply(r),
                    )
                  }
                >
                  {flag.key === "duplicate" ? "Not a duplicate: continue" : "Accept this total: continue"}
                </Button>
              </>
            )}
          </div>
        ))}
      <ErrorLine text={error} />
    </div>
  );
}

function Primary({ detail, port, apply }: { detail: PayableDetail; port: BillingPort; apply: (r: PayableResult) => void }) {
  const { pending, error, run } = useAction();
  const [date, setDate] = useState(detail.scheduledFor ?? detail.dueOn ?? new Date().toISOString().slice(0, 10));
  const [reason, setReason] = useState("");
  const state = detail.state;
  const canPay = !detail.flags.some((flag) => flag.key === "duplicate" || flag.key === "mismatch" || flag.key === "missing_info");
  if (state === "paid") return null;
  if (state === "blocked") {
    return (
      <div className="space-y-2 rounded-2xl border border-line p-3">
        <label className="block text-xs text-muted">
          How was the block resolved?
          <input className={FIELD} value={reason} onChange={(event) => setReason(event.target.value)} />
        </label>
        <Button
          type="button"
          size="sm"
          disabled={pending}
          onClick={() => run(() => port.unblock(detail.id, reason)).then((r) => r && apply(r))}
        >
          Remove block
        </Button>
        <ErrorLine text={error} />
      </div>
    );
  }
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {detail.status === "received" ? (
          <Button type="button" disabled={pending} onClick={() => run(() => port.submit(detail.id)).then((r) => r && apply(r))}>
            Send for approval
          </Button>
        ) : null}
        {detail.status === "awaiting_approval" ? (
          <Button type="button" disabled={pending || !canPay} onClick={() => run(() => port.approve(detail.id)).then((r) => r && apply(r))}>
            Approve and schedule
          </Button>
        ) : null}
        {detail.approved ? (
          <Button
            type="button"
            variant="outline"
            disabled={pending || !canPay}
            onClick={() => run(() => port.markPaid(detail.id)).then((r) => r && apply(r))}
          >
            Mark paid
          </Button>
        ) : null}
      </div>
      {detail.approved ? (
        <div className="flex items-end gap-2">
          <label className="text-xs text-muted">
            Pay on
            <input className={FIELD} type="date" value={date} onChange={(event) => setDate(event.target.value)} />
          </label>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={pending || !canPay}
            onClick={() => run(() => port.schedule(detail.id, date)).then((r) => r && apply(r))}
          >
            Reschedule
          </Button>
        </div>
      ) : null}
      {!canPay ? <p className="text-xs text-muted">Approval, scheduling and payment wait until the review above is done.</p> : null}
      <ErrorLine text={error} />
    </div>
  );
}

function CategoryBox({ detail, port, apply }: { detail: PayableDetail; port: BillingPort; apply: (r: PayableResult) => void }) {
  const { pending, error, run } = useAction();
  return (
    <div className="rounded-2xl border border-line p-3">
      <label className="block text-xs text-muted">
        Counted as (for budgets and margin)
        <select
          className={FIELD}
          value={detail.category}
          disabled={pending}
          onChange={(event) => run(() => port.updatePayable(detail.id, { category: event.target.value })).then((r) => r && apply(r))}
        >
          {CATEGORIES.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
      </label>
      <ErrorLine text={error} />
    </div>
  );
}

function TermsBox({ detail, port, apply }: { detail: PayableDetail; port: BillingPort; apply: (r: PayableResult) => void }) {
  const { pending, error, run } = useAction();
  const [pct, setPct] = useState(detail.discountPct ? String(detail.discountPct) : "");
  const [days, setDays] = useState(detail.discountDays ? String(detail.discountDays) : "");
  return (
    <div className="rounded-2xl border border-line p-3">
      <p className="text-xs text-muted">Early-pay terms (optional). For 2/10 net 30, type 2 and 10.</p>
      <div className="mt-1 grid grid-cols-2 gap-2">
        <label className="text-xs text-muted">
          Discount percent
          <input className={FIELD} inputMode="decimal" value={pct} onChange={(event) => setPct(event.target.value)} />
        </label>
        <label className="text-xs text-muted">
          If paid within (days)
          <input className={FIELD} inputMode="numeric" value={days} onChange={(event) => setDays(event.target.value)} />
        </label>
      </div>
      <Button
        type="button"
        size="sm"
        variant="outline"
        className="mt-2"
        disabled={pending}
        onClick={() =>
          run(() => port.updatePayable(detail.id, { discountPct: Number(pct || 0), discountDays: Number(days || 0) })).then(
            (r) => r && apply(r),
          )
        }
      >
        Save terms
      </Button>
      <ErrorLine text={error} />
    </div>
  );
}

function MatchBox({ detail, port, apply }: { detail: PayableDetail; port: BillingPort; apply: (r: PayableResult) => void }) {
  const { pending, error, run } = useAction();
  return (
    <Collapse label="Match to a purchase order or expense">
      {detail.matchOptions.length === 0 ? (
        <p className="text-xs text-muted">No purchase orders or expenses on file for this supplier.</p>
      ) : null}
      <ul className="space-y-1">
        {detail.matchOptions.map((option) => (
          <li key={option.id} className="flex items-center justify-between gap-2 text-sm">
            <span>
              {option.kind === "purchase_order" ? "PO" : "Expense"} {option.number} · {usd(option.amount)}
            </span>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={pending || detail.matchedTo.endsWith(option.number)}
              onClick={() => run(() => port.match(detail.id, option.id)).then((r) => r && apply(r))}
            >
              {detail.matchedTo.endsWith(option.number) ? "Matched" : "Match"}
            </Button>
          </li>
        ))}
      </ul>
      {detail.matchedTo ? (
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={pending}
          onClick={() => run(() => port.match(detail.id, null)).then((r) => r && apply(r))}
        >
          Remove match
        </Button>
      ) : null}
      <ErrorLine text={error} />
    </Collapse>
  );
}

function EditBox({ detail, port, apply }: { detail: PayableDetail; port: BillingPort; apply: (r: PayableResult) => void }) {
  const { pending, error, run } = useAction();
  const [supplier, setSupplier] = useState(detail.supplier);
  const [number, setNumber] = useState(detail.number);
  const [amount, setAmount] = useState(String(detail.amount || ""));
  const [due, setDue] = useState(detail.dueOn ?? "");
  const [po, setPo] = useState(detail.poNumber);
  const missing = detail.flags.some((flag) => flag.key === "missing_info");
  return (
    <Collapse label="Edit details" open={missing}>
      <p className="text-xs text-muted">Changing details resets earlier review decisions.</p>
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs text-muted">
          Supplier
          <input className={FIELD} value={supplier} onChange={(event) => setSupplier(event.target.value)} />
        </label>
        <label className="text-xs text-muted">
          Invoice number
          <input className={FIELD} value={number} onChange={(event) => setNumber(event.target.value)} />
        </label>
        <label className="text-xs text-muted">
          Amount
          <input className={FIELD} type="number" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} />
        </label>
        <label className="text-xs text-muted">
          Due date
          <input className={FIELD} type="date" value={due} onChange={(event) => setDue(event.target.value)} />
        </label>
        <label className="col-span-2 text-xs text-muted">
          PO number on the invoice
          <input className={FIELD} value={po} onChange={(event) => setPo(event.target.value)} />
        </label>
      </div>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={pending}
        onClick={() =>
          run(() =>
            port.updatePayable(detail.id, {
              supplierName: supplier,
              number,
              amount: amount ? Number(amount) : undefined,
              dueOn: due || undefined,
              poNumber: po,
            }),
          ).then((r) => r && apply(r))
        }
      >
        Save details
      </Button>
      <ErrorLine text={error} />
    </Collapse>
  );
}

function BlockBox({ detail, port, apply }: { detail: PayableDetail; port: BillingPort; apply: (r: PayableResult) => void }) {
  const { pending, error, run } = useAction();
  const [reason, setReason] = useState("");
  return (
    <Collapse label="Block this invoice">
      <label className="block text-xs text-muted">
        Why?
        <input className={FIELD} value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={pending}
        onClick={() => run(() => port.block(detail.id, reason)).then((r) => r && apply(r))}
      >
        Block payment
      </Button>
      <ErrorLine text={error} />
    </Collapse>
  );
}
