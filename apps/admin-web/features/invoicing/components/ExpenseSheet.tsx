"use client";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { useCallback, useEffect, useState } from "react";
import { CATEGORIES, money } from "../finance";
import { FIELD, shortDate } from "../format";
import type { BillingPort } from "../ports";
import type { ExpenseDetail, ExpenseResult, Receivable } from "../types";
import { Timeline } from "./Timeline";
import { Collapse, ErrorLine, useAction } from "./bits";

export function ExpenseSheet({
  id,
  port,
  jobs,
  onClose,
  onChanged,
}: { id: string | null; port: BillingPort; jobs: Receivable[]; onClose: () => void; onChanged: (message: string) => void }) {
  const [detail, setDetail] = useState<ExpenseDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [flash, setFlash] = useState("");

  useEffect(() => {
    setDetail(null);
    setFailed(false);
    setFlash("");
    if (!id) return;
    port
      .expense(id)
      .then(setDetail)
      .catch(() => setFailed(true));
  }, [id, port]);

  const apply = useCallback(
    (result: ExpenseResult) => {
      setDetail(result.expense);
      setFlash(result.message);
      onChanged(result.message);
    },
    [onChanged],
  );

  return (
    <Sheet open={!!id} onOpenChange={(open) => (open ? null : onClose())}>
      {id ? (
        <SheetContent title={detail ? `${detail.vendor} · ${money(detail.amount)}` : "Expense"} overlay={false} className="max-w-lg">
          {failed ? <p className="text-sm">This expense could not load.</p> : null}
          {flash ? (
            <p role="status" className="mb-3 rounded-2xl border border-line bg-ink/5 px-3 py-2 text-sm">
              {flash}
            </p>
          ) : null}
          {detail ? (
            <Body detail={detail} port={port} jobs={jobs} apply={apply} />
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
  jobs,
  apply,
}: { detail: ExpenseDetail; port: BillingPort; jobs: Receivable[]; apply: (r: ExpenseResult) => void }) {
  const { pending, error, run } = useAction();
  const [reason, setReason] = useState("");
  const [category, setCategory] = useState(detail.category);
  const [job, setJob] = useState(detail.invoiceId ?? "");
  const [description, setDescription] = useState(detail.description);
  const waiting = detail.status === "submitted";
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <Fact label="Total" value={money(detail.amount)} big />
        <Fact label="Date" value={shortDate(detail.spentOn)} />
        <Fact label="Category" value={detail.category} />
        <Fact
          label="Job"
          value={detail.invoiceNumber ? `${detail.invoiceNumber} · ${detail.contactName}` : detail.contactName || "Not tied to a job"}
        />
        <Fact label="Submitted by" value={detail.submittedBy || "Unknown"} />
        <Fact
          label="Status"
          value={
            waiting
              ? detail.ownerOnly
                ? "Needs an owner"
                : "Needs approval"
              : detail.status === "approved"
                ? `Approved by ${detail.decidedBy}`
                : `Rejected by ${detail.decidedBy}`
          }
        />
      </dl>
      {detail.description ? <p className="text-sm">{detail.description}</p> : null}
      {detail.rejectReason ? (
        <p className="rounded-2xl border border-dashed border-line px-3 py-2 text-sm">Rejected because: {detail.rejectReason}</p>
      ) : null}
      {waiting ? (
        <div className="space-y-2 rounded-2xl border border-line p-3">
          <div className="flex gap-2">
            <Button type="button" disabled={pending} onClick={() => run(() => port.approveExpense(detail.id)).then((r) => r && apply(r))}>
              Approve
            </Button>
          </div>
          <label className="block text-xs text-muted">
            Reason, if you reject it (kept in the history)
            <input
              className={FIELD}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="For example: personal purchase"
            />
          </label>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={pending}
            onClick={() => run(() => port.rejectExpense(detail.id, reason)).then((r) => r && apply(r))}
          >
            Reject
          </Button>
          {detail.ownerOnly ? <p className="text-xs text-muted">Over the owner limit, so only an owner can decide this one.</p> : null}
        </div>
      ) : null}
      {waiting ? (
        <Collapse label="Edit details">
          <label className="block text-xs text-muted">
            Category
            <select className={FIELD} value={category} onChange={(event) => setCategory(event.target.value)}>
              {CATEGORIES.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label className="block text-xs text-muted">
            What it was for
            <input className={FIELD} value={description} onChange={(event) => setDescription(event.target.value)} />
          </label>
          <label className="block text-xs text-muted">
            Job
            <select className={FIELD} value={job} onChange={(event) => setJob(event.target.value)}>
              <option value="">Not tied to a job</option>
              {jobs
                .filter((row) => row.state !== "draft")
                .map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.number} · {row.customer} · {row.title}
                  </option>
                ))}
            </select>
          </label>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={pending}
            onClick={() =>
              run(() =>
                port.updateExpense(detail.id, {
                  category,
                  description,
                  ...(job !== (detail.invoiceId ?? "") ? { invoiceId: job || null } : {}),
                }),
              ).then((r) => r && apply(r))
            }
          >
            Save changes
          </Button>
        </Collapse>
      ) : null}
      {detail.receiptText ? (
        <Collapse label="Receipt text">
          <pre className="whitespace-pre-wrap text-xs text-muted">{detail.receiptText}</pre>
        </Collapse>
      ) : null}
      <ErrorLine text={error} />
      <Timeline events={detail.events} />
    </div>
  );
}

function Fact({ label, value, big }: { label: string; value: string; big?: boolean }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className={big ? "text-xl font-semibold tabular-nums" : ""}>{value}</dd>
    </div>
  );
}
