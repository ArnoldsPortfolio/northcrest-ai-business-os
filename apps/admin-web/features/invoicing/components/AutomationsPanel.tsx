"use client";

import { Button } from "@/components/ui/button";
import { useEffect, useState } from "react";
import { FIELD, shortDate, usd } from "../format";
import type { BillingPort } from "../ports";
import type { Automations, Recurring as RecurringItem, Sources } from "../types";
import { Collapse, ErrorLine, useAction } from "./bits";

export function AutomationsPanel({
  data,
  sources,
  port,
  onData,
  onDone,
}: { data: Automations; sources: Sources; port: BillingPort; onData: (data: Automations) => void; onDone: (message: string) => void }) {
  const { pending, error, run } = useAction();
  const s = data.settings;

  const toggle = (key: string, on: boolean) => run(() => port.saveAutomations({ [key]: { on } })).then((r) => r && onData(r));

  return (
    <section aria-label="Automations" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-medium">Automations</h2>
          <p className="text-xs text-muted">
            Each one is optional. Anything uncertain goes to the review queue instead of being decided for you.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          disabled={pending}
          onClick={() =>
            run(() => port.runAutomations()).then((r) => {
              if (!r) return;
              onData(r);
              onDone(r.message);
            })
          }
        >
          {pending ? "Running" : "Run now"}
        </Button>
      </div>
      <ErrorLine text={error} />
      {data.lastRun ? (
        <p className="text-xs text-muted">
          Last run {data.lastRun.ranAt.slice(0, 16).replace("T", " ")}: {data.lastRun.reminders} reminders, {data.lastRun.recurringCreated}{" "}
          recurring, {data.lastRun.routed} routed, {data.lastRun.matched} matched, {data.lastRun.reconciled} reconciled.
        </p>
      ) : null}
      <ul className="grid gap-3 md:grid-cols-2">
        {data.items.map((item) => (
          <li key={item.key} className="rounded-2xl border border-line p-3">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-sm font-medium">{item.label}</p>
                <p className="text-xs text-muted">{item.description}</p>
              </div>
              <label className="flex shrink-0 items-center gap-1.5 text-xs">
                <input
                  type="checkbox"
                  role="switch"
                  aria-checked={item.on}
                  aria-label={`${item.label} on`}
                  checked={item.on}
                  disabled={pending}
                  onChange={(event) => toggle(item.key, event.target.checked)}
                />
                {item.on ? "On" : "Off"}
              </label>
            </div>
            <p className="mt-2 text-xs">
              <span className="text-muted">Status: </span>
              {item.status}
            </p>
            {item.key === "reminders" && item.on ? (
              <ReminderDays before={s.reminders.beforeDays} after={s.reminders.afterDays} port={port} onData={onData} />
            ) : null}
            {item.key === "routing" && item.on ? <Routing data={data} port={port} onData={onData} /> : null}
          </li>
        ))}
      </ul>
      <Recurring items={sources.recurring} sources={sources} port={port} onDone={onDone} />
    </section>
  );
}

const parse = (text: string) =>
  text
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean)
    .map(Number);

function ReminderDays({
  before,
  after,
  port,
  onData,
}: { before: number[]; after: number[]; port: BillingPort; onData: (data: Automations) => void }) {
  const { pending, error, run } = useAction();
  const [b, setB] = useState(before.join(", "));
  const [a, setA] = useState(after.join(", "));
  useEffect(() => {
    setB(before.join(", "));
    setA(after.join(", "));
  }, [before, after]);
  return (
    <div className="mt-2 space-y-2">
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs text-muted">
          Days before due
          <input className={FIELD} value={b} onChange={(event) => setB(event.target.value)} />
        </label>
        <label className="text-xs text-muted">
          Days after due
          <input className={FIELD} value={a} onChange={(event) => setA(event.target.value)} />
        </label>
      </div>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={pending}
        onClick={() =>
          run(() => port.saveAutomations({ reminders: { beforeDays: parse(b), afterDays: parse(a) } })).then((r) => r && onData(r))
        }
      >
        Save reminder days
      </Button>
      <p className="text-xs text-muted">Reminders stop on their own as soon as a payment is recorded or the invoice is disputed.</p>
      <ErrorLine text={error} />
    </div>
  );
}

function Routing({ data, port, onData }: { data: Automations; port: BillingPort; onData: (data: Automations) => void }) {
  const { pending, error, run } = useAction();
  const r = data.settings.routing;
  const [approver, setApprover] = useState(r.approverUserId ?? "");
  const [large, setLarge] = useState(String(r.largeAmount));
  const [second, setSecond] = useState(r.largeApproverUserId ?? "");
  return (
    <div className="mt-2 space-y-2">
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs text-muted">
          Approver
          <select className={FIELD} value={approver} onChange={(event) => setApprover(event.target.value)}>
            <option value="">Whoever adds it</option>
            {data.people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.fullName}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-muted">
          Large invoice from
          <input className={FIELD} type="number" min="0" value={large} onChange={(event) => setLarge(event.target.value)} />
        </label>
        <label className="col-span-2 text-xs text-muted">
          Second approver for large invoices
          <select className={FIELD} value={second} onChange={(event) => setSecond(event.target.value)}>
            <option value="">Same approver</option>
            {data.people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.fullName}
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
          run(() =>
            port.saveAutomations({
              routing: { approverUserId: approver || null, largeAmount: Number(large), largeApproverUserId: second || null },
            }),
          ).then((res) => res && onData(res))
        }
      >
        Save routing
      </Button>
      <p className="text-xs text-muted">Invoices from {usd(Number(large) || 0)} up go to the second approver.</p>
      <ErrorLine text={error} />
    </div>
  );
}

function Recurring({
  items,
  sources,
  port,
  onDone,
}: { items: RecurringItem[]; sources: Sources; port: BillingPort; onDone: (message: string) => void }) {
  const [list, setList] = useState(items);
  const { pending, error, run } = useAction();
  const [contactId, setContactId] = useState(sources.contacts[0]?.id ?? "");
  const [title, setTitle] = useState("");
  const [amount, setAmount] = useState("");
  const [cadence, setCadence] = useState<"weekly" | "monthly" | "quarterly">("monthly");
  const [start, setStart] = useState(new Date().toISOString().slice(0, 10));
  useEffect(() => setList(items), [items]);

  function add(event: React.FormEvent) {
    event.preventDefault();
    run(() => port.createRecurring({ contactId, title, amount: Number(amount), cadence, startOn: start, netDays: 14 })).then((r) => {
      if (!r) return;
      setList(r.recurring);
      setTitle("");
      setAmount("");
      onDone(r.message);
    });
  }

  return (
    <div className="space-y-2">
      <h3 className="text-sm font-medium">Recurring invoices</h3>
      {list.length === 0 ? <p className="text-xs text-muted">None yet.</p> : null}
      <ul className="divide-y divide-line rounded-2xl border border-line">
        {list.map((item) => (
          <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 text-sm">
            <span>
              {item.contactName} · {item.title} · {usd(item.amount)} {item.cadence}
              <span className="block text-xs text-muted">{item.active ? `Next on ${shortDate(item.nextOn)}` : "Paused"}</span>
            </span>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={pending}
              onClick={() =>
                run(() => port.setRecurring(item.id, !item.active)).then((r) => {
                  if (!r) return;
                  setList(r.recurring);
                  onDone(r.message);
                })
              }
            >
              {item.active ? "Pause" : "Resume"}
            </Button>
          </li>
        ))}
      </ul>
      <Collapse label="Set up a recurring invoice">
        <form onSubmit={add} className="grid grid-cols-2 gap-2">
          <label className="text-xs text-muted">
            Customer
            <select className={FIELD} value={contactId} onChange={(event) => setContactId(event.target.value)}>
              {sources.contacts.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.fullName}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-muted">
            Description
            <input className={FIELD} value={title} onChange={(event) => setTitle(event.target.value)} required />
          </label>
          <label className="text-xs text-muted">
            Amount
            <input
              className={FIELD}
              type="number"
              min="0.01"
              step="0.01"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              required
            />
          </label>
          <label className="text-xs text-muted">
            Repeats
            <select className={FIELD} value={cadence} onChange={(event) => setCadence(event.target.value as typeof cadence)}>
              <option value="weekly">Every week</option>
              <option value="monthly">Every month</option>
              <option value="quarterly">Every quarter</option>
            </select>
          </label>
          <label className="text-xs text-muted">
            First invoice on
            <input className={FIELD} type="date" value={start} onChange={(event) => setStart(event.target.value)} required />
          </label>
          <div className="flex items-end">
            <Button type="submit" size="sm" disabled={pending}>
              Save schedule
            </Button>
          </div>
        </form>
        <ErrorLine text={error} />
      </Collapse>
    </div>
  );
}
