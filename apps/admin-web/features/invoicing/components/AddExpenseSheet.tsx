"use client";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { useState } from "react";
import { CATEGORIES } from "../finance";
import { FIELD } from "../format";
import type { BillingPort } from "../ports";
import type { Receivable } from "../types";
import { Collapse, ErrorLine, useAction } from "./bits";

export function AddExpenseSheet({
  open,
  port,
  jobs,
  onClose,
  onAdded,
}: { open: boolean; port: BillingPort; jobs: Receivable[]; onClose: () => void; onAdded: (message: string, id: string) => void }) {
  return (
    <Sheet open={open} onOpenChange={(next) => (next ? null : onClose())}>
      {open ? (
        <SheetContent title="Add expense" overlay={false} className="max-w-md">
          <Form port={port} jobs={jobs} onAdded={onAdded} />
        </SheetContent>
      ) : null}
    </Sheet>
  );
}

function Form({ port, jobs, onAdded }: { port: BillingPort; jobs: Receivable[]; onAdded: (message: string, id: string) => void }) {
  const { pending, error, run } = useAction();
  const [text, setText] = useState("");
  const [vendor, setVendor] = useState("");
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState("");
  const [category, setCategory] = useState("Materials");
  const [description, setDescription] = useState("");
  const [job, setJob] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const result = await run(() =>
      port.createExpense({
        text: text || undefined,
        vendor: vendor || undefined,
        amount: amount ? Number(amount) : undefined,
        spentOn: date || undefined,
        category,
        description: description || undefined,
        invoiceId: job || undefined,
      }),
    );
    if (result) onAdded(result.message, result.expense.id);
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="text-xs text-muted">
        Paste the receipt text or choose a text file. The vendor, total and date are read for you. If a total cannot be found it asks you to
        type it, and it never guesses.
      </p>
      <label className="block text-sm">
        Receipt text
        <textarea
          className={FIELD}
          rows={5}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={"Ridgeline Hardware\n2026-12-03\nTotal: $48.20"}
        />
      </label>
      <label className="block text-sm">
        Or choose a file
        <input
          className="mt-1 block text-sm"
          type="file"
          accept=".txt,.csv,text/plain"
          onChange={async (event) => setText((await event.target.files?.[0]?.text()) ?? text)}
        />
      </label>
      <Collapse label="Enter it by hand instead">
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-muted">
            Vendor
            <input className={FIELD} value={vendor} onChange={(event) => setVendor(event.target.value)} />
          </label>
          <label className="text-xs text-muted">
            Total
            <input className={FIELD} type="number" step="0.01" min="0" value={amount} onChange={(event) => setAmount(event.target.value)} />
          </label>
          <label className="col-span-2 text-xs text-muted">
            Date
            <input className={FIELD} type="date" value={date} onChange={(event) => setDate(event.target.value)} />
          </label>
        </div>
      </Collapse>
      <label className="block text-sm">
        Category
        <select className={FIELD} value={category} onChange={(event) => setCategory(event.target.value)}>
          {CATEGORIES.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
      </label>
      <label className="block text-sm">
        What it was for
        <input className={FIELD} value={description} onChange={(event) => setDescription(event.target.value)} />
      </label>
      <label className="block text-sm">
        Job (optional)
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
      <ErrorLine text={error} />
      <Button type="submit" disabled={pending} className="w-full">
        {pending ? "Adding" : "Submit for approval"}
      </Button>
    </form>
  );
}
