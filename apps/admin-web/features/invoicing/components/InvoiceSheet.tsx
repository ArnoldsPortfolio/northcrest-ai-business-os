"use client";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { useCallback, useEffect, useState } from "react";
import { FIELD, dueText, usd } from "../format";
import type { BillingPort } from "../ports";
import type { Contact, PaymentKind, PaymentMethod, ReceivableDetail, ReceivableResult } from "../types";
import { PaymentList, Timeline } from "./Timeline";
import { Collapse, ErrorLine, FlagBadges, ReceivableBadge, useAction } from "./bits";

export function InvoiceSheet({
  id,
  port,
  today,
  contacts,
  onClose,
  onChanged,
}: {
  id: string | null;
  port: BillingPort;
  today: string;
  contacts: Contact[];
  onClose: () => void;
  onChanged: (message: string) => void;
}) {
  const [detail, setDetail] = useState<ReceivableDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [flash, setFlash] = useState("");

  useEffect(() => {
    setDetail(null);
    setFailed(false);
    setFlash("");
    if (!id) return;
    port
      .receivable(id)
      .then(setDetail)
      .catch(() => setFailed(true));
  }, [id, port]);

  const apply = useCallback(
    (result: ReceivableResult) => {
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
          title={detail ? `${detail.number || "Invoice"} · ${detail.customer || "No customer"}` : "Invoice"}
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
            <Body detail={detail} port={port} today={today} contacts={contacts} apply={apply} />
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
  contacts,
  apply,
}: { detail: ReceivableDetail; port: BillingPort; today: string; contacts: Contact[]; apply: (r: ReceivableResult) => void }) {
  const open = detail.state !== "paid";
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <ReceivableBadge state={detail.state} />
        <FlagBadges flags={detail.flags} />
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <Fact label="Remaining" value={usd(detail.balance)} big />
        <Fact label="Invoice total" value={usd(detail.total)} />
        <Fact label="Already paid" value={usd(detail.paid)} />
        <Fact label="Due" value={detail.dueOn ? `${detail.dueOn} · ${dueText(detail.dueOn, today, detail.daysOverdue)}` : "No due date"} />
        <Fact label="Owner" value={detail.owner || "Unassigned"} />
        <Fact label="Email" value={detail.contactEmail || "None on file"} />
      </dl>
      {detail.flags.map((flag) => (
        <p key={flag.key} className="rounded-2xl border border-dashed border-ink/50 px-3 py-2 text-sm">
          <span className="font-medium">{flag.label}.</span> {flag.detail}
        </p>
      ))}
      <Primary detail={detail} port={port} apply={apply} />
      {open ? <Fix detail={detail} port={port} contacts={contacts} apply={apply} /> : null}
      {open && detail.state !== "draft" ? <PaymentForm detail={detail} port={port} apply={apply} /> : null}
      {detail.state === "draft" ? <PaymentForm detail={detail} port={port} apply={apply} deposit /> : null}
      {detail.state === "disputed" ? <Resolve detail={detail} port={port} apply={apply} /> : null}
      {open && detail.state !== "draft" && detail.state !== "disputed" ? <Dispute detail={detail} port={port} apply={apply} /> : null}
      {open && detail.state !== "draft" ? (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={detail.remindersOn}
            onChange={(event) => port.setReminders(detail.id, event.target.checked).then(apply)}
          />
          Send automatic reminders for this invoice
        </label>
      ) : null}
      {detail.payLink ? (
        <p className="text-xs text-muted">
          Online payment link (sample until a payment provider is connected): <span className="break-all">{detail.payLink}</span>
        </p>
      ) : null}
      <PaymentList payments={detail.payments} />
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

function Primary({ detail, port, apply }: { detail: ReceivableDetail; port: BillingPort; apply: (r: ReceivableResult) => void }) {
  const { pending, error, run } = useAction();
  const [online, setOnline] = useState(true);
  if (detail.state === "draft") {
    return (
      <div className="space-y-2 rounded-2xl border border-line p-3">
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={online} onChange={(event) => setOnline(event.target.checked)} />
          Include an online payment link
        </label>
        <Button type="button" disabled={pending} onClick={() => run(() => port.sendInvoice(detail.id, online)).then((r) => r && apply(r))}>
          {pending ? "Sending" : "Send invoice"}
        </Button>
        <ErrorLine text={error} />
      </div>
    );
  }
  if (["sent", "viewed", "partially_paid", "overdue"].includes(detail.state)) {
    return (
      <div className="space-y-2">
        <Button
          type="button"
          variant={detail.nextAction.key === "remind" ? "default" : "outline"}
          disabled={pending}
          onClick={() => run(() => port.remind(detail.id)).then((r) => r && apply(r))}
        >
          {pending ? "Sending" : "Send payment reminder"}
        </Button>
        {detail.lastReminderAt ? <p className="text-xs text-muted">Last reminder {detail.lastReminderAt.slice(0, 10)}</p> : null}
        <ErrorLine text={error} />
      </div>
    );
  }
  return null;
}

function PaymentForm({
  detail,
  port,
  apply,
  deposit,
}: { detail: ReceivableDetail; port: BillingPort; apply: (r: ReceivableResult) => void; deposit?: boolean }) {
  const { pending, error, run } = useAction();
  const [amount, setAmount] = useState(String(detail.balance));
  const [kind, setKind] = useState<PaymentKind>(deposit ? "deposit" : "payment");
  const [method, setMethod] = useState<PaymentMethod>("card");
  const [date, setDate] = useState(today());

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = Number(amount);
    const type = kind === "payment" && value >= detail.balance ? "final" : kind;
    run(() => port.recordPayment(detail.id, { amount: value, kind: type, method, receivedOn: date })).then((r) => r && apply(r));
  }

  return (
    <Collapse label={deposit ? "Record a deposit" : "Record a payment"} open={detail.nextAction.key === "payment"}>
      <form onSubmit={submit} className="grid grid-cols-2 gap-2">
        <label className="text-xs text-muted">
          Amount
          <input
            className={FIELD}
            type="number"
            step="0.01"
            min="0.01"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            required
          />
        </label>
        <label className="text-xs text-muted">
          Type
          <select className={FIELD} value={kind} onChange={(event) => setKind(event.target.value as PaymentKind)}>
            <option value="payment">Payment</option>
            <option value="deposit">Deposit</option>
            <option value="partial">Partial payment</option>
            <option value="final">Final payment</option>
          </select>
        </label>
        <label className="text-xs text-muted">
          Method
          <select className={FIELD} value={method} onChange={(event) => setMethod(event.target.value as PaymentMethod)}>
            <option value="card">Card</option>
            <option value="bank">Bank transfer</option>
            <option value="cash">Cash</option>
            <option value="check">Check</option>
            <option value="other">Other</option>
          </select>
        </label>
        <label className="text-xs text-muted">
          Received on
          <input className={FIELD} type="date" value={date} onChange={(event) => setDate(event.target.value)} required />
        </label>
        <div className="col-span-2 flex items-center gap-2">
          <Button type="submit" size="sm" disabled={pending}>
            {pending ? "Saving" : "Save payment"}
          </Button>
          <Button type="button" size="sm" variant="outline" onClick={() => setAmount(String(detail.balance))}>
            Full balance
          </Button>
        </div>
        <div className="col-span-2">
          <ErrorLine text={error} />
        </div>
      </form>
    </Collapse>
  );
}

const today = () => new Date().toISOString().slice(0, 10);

function Dispute({ detail, port, apply }: { detail: ReceivableDetail; port: BillingPort; apply: (r: ReceivableResult) => void }) {
  const { pending, error, run } = useAction();
  const [reason, setReason] = useState("");
  return (
    <Collapse label="Customer disputes this invoice">
      <label className="block text-xs text-muted">
        What is the dispute?
        <textarea className={FIELD} rows={2} value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={pending}
        onClick={() => run(() => port.dispute(detail.id, reason)).then((r) => r && apply(r))}
      >
        Mark as disputed
      </Button>
      <ErrorLine text={error} />
    </Collapse>
  );
}

function Resolve({ detail, port, apply }: { detail: ReceivableDetail; port: BillingPort; apply: (r: ReceivableResult) => void }) {
  const { pending, error, run } = useAction();
  const [note, setNote] = useState("");
  const [credit, setCredit] = useState("");
  return (
    <div className="space-y-2 rounded-2xl border border-line p-3">
      <h3 className="text-sm font-medium">Resolve the dispute</h3>
      <p className="text-xs text-muted">A person has to close this. Payments and reminders stay on hold until then.</p>
      <label className="block text-xs text-muted">
        What was decided?
        <textarea className={FIELD} rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <label className="block text-xs text-muted">
        Credit to give (leave empty if the invoice stands)
        <input className={FIELD} type="number" min="0" step="0.01" value={credit} onChange={(event) => setCredit(event.target.value)} />
      </label>
      <Button
        type="button"
        size="sm"
        disabled={pending}
        onClick={() =>
          run(() =>
            port.resolveDispute(detail.id, credit ? { outcome: "credit", creditAmount: Number(credit), note } : { outcome: "keep", note }),
          ).then((r) => r && apply(r))
        }
      >
        {credit ? "Give credit and resolve" : "Invoice stands: resolve"}
      </Button>
      <ErrorLine text={error} />
    </div>
  );
}

function Fix({
  detail,
  port,
  contacts,
  apply,
}: { detail: ReceivableDetail; port: BillingPort; contacts: Contact[]; apply: (r: ReceivableResult) => void }) {
  const { pending, error, run } = useAction();
  const [due, setDue] = useState(detail.dueOn ?? "");
  const [contact, setContact] = useState(detail.contactId ?? "");
  const missing = detail.flags.some((flag) => flag.key === "missing_info");
  return (
    <Collapse label="Edit details" open={missing}>
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs text-muted">
          Due date
          <input className={FIELD} type="date" value={due} onChange={(event) => setDue(event.target.value)} />
        </label>
        <label className="text-xs text-muted">
          Customer
          <select className={FIELD} value={contact} onChange={(event) => setContact(event.target.value)}>
            <option value="">Choose</option>
            {contacts.map((item) => (
              <option key={item.id} value={item.id}>
                {item.fullName}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={pending}
        onClick={() =>
          run(() => port.updateInvoice(detail.id, { dueOn: due || undefined, contactId: contact || undefined })).then((r) => r && apply(r))
        }
      >
        Save details
      </Button>
      <ErrorLine text={error} />
    </Collapse>
  );
}
