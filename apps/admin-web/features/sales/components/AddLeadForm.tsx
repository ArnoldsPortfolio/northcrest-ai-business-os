"use client";

import { Button } from "@/components/ui/button";
import { serverDetail } from "@/features/mail/mail";
import { api } from "@/lib/api";
import { useState } from "react";
import { VisitFields, useTechnicians } from "./VisitFields";

const FIELD = "mt-1 min-h-11 w-full rounded-xl border border-line bg-transparent px-3 py-2 text-sm";

/** Staff type in a lead who called or walked in. A visit time is optional; with one, the confirmation text states it. */
export function AddLeadForm({ onDone, onCancel }: { onDone: (message: string) => void; onCancel: () => void }) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [problem, setProblem] = useState("");
  const [text, setText] = useState(false);
  const [booking, setBooking] = useState(false);
  const [when, setWhen] = useState("");
  const [who, setWho] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const people = useTechnicians(booking);

  async function submit() {
    setBusy(true);
    setError("");
    try {
      const body = { name, phone, email, problem, sms_consent: text, ...(booking && when ? { visit_at: when, technician_id: who } : {}) };
      const result = await api<{ message: string }>("/v1/leads", { method: "POST", body: JSON.stringify(body) });
      onDone(text && phone ? `${result.message}. A text goes to ${name.split(" ")[0]} if texting is turned on.` : result.message);
    } catch (caught) {
      setError((caught instanceof Error ? serverDetail(caught) : "") || "That lead could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      aria-label="Add a lead"
      className="space-y-3 rounded-3xl border border-line glass-card p-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && (phone.trim() || email.trim())) submit();
      }}
    >
      <h2 className="font-medium">Add a lead</h2>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="block text-sm">
          Name
          <input className={FIELD} value={name} onChange={(event) => setName(event.target.value)} autoComplete="off" />
        </label>
        <label className="block text-sm">
          Phone
          <input className={FIELD} type="tel" value={phone} onChange={(event) => setPhone(event.target.value)} autoComplete="off" />
        </label>
        <label className="block text-sm">
          Email (optional)
          <input className={FIELD} type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="off" />
        </label>
        <label className="block text-sm">
          What they need
          <input className={FIELD} value={problem} onChange={(event) => setProblem(event.target.value)} />
        </label>
      </div>
      <label className="flex min-h-10 items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1 h-4 w-4" checked={text} onChange={(event) => setText(event.target.checked)} />
        <span>They said it is OK to text them about this request</span>
      </label>
      <label className="flex min-h-10 items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1 h-4 w-4" checked={booking} onChange={(event) => setBooking(event.target.checked)} />
        <span>Book a visit now</span>
      </label>
      {booking ? <VisitFields people={people} when={when} who={who} onWhen={setWhen} onWho={setWho} /> : null}
      {error ? (
        <p role="alert" className="rounded-xl border border-dashed border-ink/50 px-3 py-2 text-sm">
          {error}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button type="submit" className="min-h-10" disabled={busy || !name.trim() || !(phone.trim() || email.trim())}>
          {busy ? "Saving…" : "Save lead"}
        </Button>
        <Button type="button" variant="outline" className="min-h-10" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
