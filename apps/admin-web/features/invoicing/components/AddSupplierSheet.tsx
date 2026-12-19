"use client";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { useState } from "react";
import { FIELD } from "../format";
import type { BillingPort } from "../ports";
import { Collapse, ErrorLine, useAction } from "./bits";

export function AddSupplierSheet({
  open,
  port,
  onClose,
  onAdded,
}: { open: boolean; port: BillingPort; onClose: () => void; onAdded: (message: string, id: string) => void }) {
  return (
    <Sheet open={open} onOpenChange={(next) => (next ? null : onClose())}>
      {open ? (
        <SheetContent title="Add supplier invoice" overlay={false} className="max-w-md">
          <Form port={port} onAdded={onAdded} />
        </SheetContent>
      ) : null}
    </Sheet>
  );
}

function Form({ port, onAdded }: { port: BillingPort; onAdded: (message: string, id: string) => void }) {
  const { pending, error, run } = useAction();
  const [text, setText] = useState("");
  const [supplier, setSupplier] = useState("");
  const [number, setNumber] = useState("");
  const [amount, setAmount] = useState("");
  const [due, setDue] = useState("");
  const [po, setPo] = useState("");

  async function readFile(file: File | undefined) {
    if (file) setText(await file.text());
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const result = await run(() =>
      port.capture({
        text: text || undefined,
        supplierName: supplier || undefined,
        number: number || undefined,
        amount: amount ? Number(amount) : undefined,
        dueOn: due || undefined,
        poNumber: po || undefined,
      }),
    );
    if (result) onAdded(result.message, result.invoice.id);
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="text-xs text-muted">
        Paste the invoice text or choose a text or email file. The supplier, number, total, due date and PO are read for you. Anything it
        cannot find goes to review.
      </p>
      <label className="block text-sm">
        Invoice text
        <textarea
          className={FIELD}
          rows={6}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={"From: Cascade Supply Co.\nInvoice No: INV-9001\nDue date: 2027-01-15\nTotal due: $412.00"}
        />
      </label>
      <label className="block text-sm">
        Or choose a file
        <input
          className="mt-1 block text-sm"
          type="file"
          accept=".txt,.csv,.eml,text/plain"
          onChange={(event) => readFile(event.target.files?.[0])}
        />
      </label>
      <Collapse label="Enter it by hand instead">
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
            PO number
            <input className={FIELD} value={po} onChange={(event) => setPo(event.target.value)} />
          </label>
        </div>
      </Collapse>
      <Button type="submit" disabled={pending || (!text.trim() && !supplier && !number && !amount)}>
        {pending ? "Adding" : "Add invoice"}
      </Button>
      <ErrorLine text={error} />
    </form>
  );
}
