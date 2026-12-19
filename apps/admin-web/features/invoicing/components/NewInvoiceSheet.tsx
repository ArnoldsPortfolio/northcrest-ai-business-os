"use client";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { useState } from "react";
import { FIELD, usd } from "../format";
import type { BillingPort } from "../ports";
import type { Sources } from "../types";
import { ErrorLine, useAction } from "./bits";

export function NewInvoiceSheet({
  open,
  port,
  sources,
  onClose,
  onCreated,
}: { open: boolean; port: BillingPort; sources: Sources | null; onClose: () => void; onCreated: (message: string, id: string) => void }) {
  return (
    <Sheet open={open} onOpenChange={(next) => (next ? null : onClose())}>
      {open ? (
        <SheetContent title="New invoice" overlay={false} className="max-w-md">
          {sources ? <Form port={port} sources={sources} onCreated={onCreated} /> : <p className="text-sm text-muted">Loading</p>}
        </SheetContent>
      ) : null}
    </Sheet>
  );
}

function Form({ port, sources, onCreated }: { port: BillingPort; sources: Sources; onCreated: (message: string, id: string) => void }) {
  const { pending, error, run } = useAction();
  const hasQuotes = sources.quotes.length > 0;
  const [mode, setMode] = useState<"estimate" | "customer">(hasQuotes ? "estimate" : "customer");
  const [quoteId, setQuoteId] = useState(sources.quotes[0]?.id ?? "");
  const [contactId, setContactId] = useState(sources.contacts[0]?.id ?? "");
  const [title, setTitle] = useState("");
  const [amount, setAmount] = useState("");
  const [netDays, setNetDays] = useState("14");
  const [online, setOnline] = useState(true);
  const [repeat, setRepeat] = useState<"" | "weekly" | "monthly" | "quarterly">("");
  const quote = sources.quotes.find((item) => item.id === quoteId);

  async function submit(sendNow: boolean) {
    const input =
      mode === "estimate"
        ? { quoteId, netDays: Number(netDays), sendNow, onlinePayment: online }
        : { contactId, title, amount: Number(amount), netDays: Number(netDays), sendNow, onlinePayment: online };
    const result = await run(async () => {
      const made = await port.createInvoice(input);
      if (repeat && mode === "customer") {
        const start = new Date();
        start.setUTCMonth(start.getUTCMonth() + (repeat === "quarterly" ? 3 : repeat === "monthly" ? 1 : 0));
        if (repeat === "weekly") start.setUTCDate(start.getUTCDate() + 7);
        await port.createRecurring({
          contactId,
          title,
          amount: Number(amount),
          cadence: repeat,
          startOn: start.toISOString().slice(0, 10),
          netDays: Number(netDays),
        });
        return { ...made, message: `${made.message}. Repeats ${repeat}.` };
      }
      return made;
    });
    if (result) onCreated(result.message, result.invoice.id);
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(true);
      }}
      className="space-y-3"
    >
      <div role="group" aria-label="Start from" className="flex gap-2">
        {hasQuotes ? (
          <Button type="button" size="sm" variant={mode === "estimate" ? "default" : "outline"} onClick={() => setMode("estimate")}>
            From an estimate
          </Button>
        ) : null}
        <Button type="button" size="sm" variant={mode === "customer" ? "default" : "outline"} onClick={() => setMode("customer")}>
          For a customer
        </Button>
      </div>
      {mode === "estimate" ? (
        <label className="block text-sm">
          Accepted estimate
          <select className={FIELD} value={quoteId} onChange={(event) => setQuoteId(event.target.value)}>
            {sources.quotes.map((item) => (
              <option key={item.id} value={item.id}>
                {item.contactName} · {item.title} · {usd(item.totalAmount)}
              </option>
            ))}
          </select>
          {quote ? <span className="mt-1 block text-xs text-muted">Customer, description and amount come from the estimate.</span> : null}
        </label>
      ) : (
        <>
          <label className="block text-sm">
            Customer
            <select className={FIELD} value={contactId} onChange={(event) => setContactId(event.target.value)}>
              {sources.contacts.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.fullName}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            What is it for?
            <input className={FIELD} value={title} onChange={(event) => setTitle(event.target.value)} required />
          </label>
          <label className="block text-sm">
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
        </>
      )}
      <label className="block text-sm">
        Payment terms
        <select className={FIELD} value={netDays} onChange={(event) => setNetDays(event.target.value)}>
          <option value="0">Due on receipt</option>
          <option value="7">Net 7</option>
          <option value="14">Net 14</option>
          <option value="30">Net 30</option>
        </select>
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={online} onChange={(event) => setOnline(event.target.checked)} />
        Include an online payment link
      </label>
      {mode === "customer" ? (
        <label className="block text-sm">
          Repeat this invoice
          <select className={FIELD} value={repeat} onChange={(event) => setRepeat(event.target.value as typeof repeat)}>
            <option value="">Do not repeat</option>
            <option value="weekly">Every week</option>
            <option value="monthly">Every month</option>
            <option value="quarterly">Every quarter</option>
          </select>
        </label>
      ) : null}
      <div className="flex gap-2">
        <Button type="submit" disabled={pending}>
          {pending ? "Working" : "Create and send"}
        </Button>
        <Button type="button" variant="outline" disabled={pending} onClick={() => void submit(false)}>
          Save as draft
        </Button>
      </div>
      <ErrorLine text={error} />
    </form>
  );
}
