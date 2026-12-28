"use client";

import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";
import { DAYS, type VoiceStatus, daysLabel, outcomeLabel, toggleDay } from "./voice";

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";
const field = "min-w-0 rounded-2xl border border-line bg-transparent px-3 py-2 text-sm";

function readable(error: unknown): string {
  const text = error instanceof Error ? error.message : "That did not work";
  try {
    return (JSON.parse(text) as { detail?: string }).detail ?? text;
  } catch {
    return text;
  }
}

/** The automated phone receptionist: on or off, who calls transfer to, when the office is open, and the calls it took. */
export function VoicePanel() {
  const status = useResource<VoiceStatus>(() => api("/v1/voice/status"), "voice-status", 20000);
  const [note, setNote] = useState("");

  async function save(body: unknown) {
    setNote("");
    try {
      const result = await api<{ message?: string }>("/v1/voice/settings", { method: "PUT", body: JSON.stringify(body) });
      setNote(result.message ?? "Saved");
      status.reload();
    } catch (error) {
      setNote(readable(error));
    }
  }

  const info = status.data;
  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="display text-4xl">Phone receptionist</h1>
        <p className="mt-1 text-sm text-muted">
          Answers your SignalWire number, says it is automated, takes the caller's need and name, and saves them as a lead. It never records
          calls.
        </p>
      </div>
      {info && !info.provider_ready ? (
        <p className="rounded-2xl border border-ink/30 glass-card p-4 text-sm">
          SignalWire is not connected yet, so no real calls reach this. Follow the Phone receptionist steps in Connect your accounts.
        </p>
      ) : null}
      {note ? <output className="block text-sm text-ink">{note}</output> : null}
      {info ? <Settings key={JSON.stringify(info.settings)} info={info} save={save} /> : null}
      {info ? (
        <section aria-label="Recent calls" className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Recent calls</h2>
          {info.calls.length === 0 ? <p className="text-sm text-muted">No calls yet.</p> : null}
          <ul className="space-y-2">
            {info.calls.map((call) => (
              <li key={call.id} className="rounded-2xl border border-line p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-ink">
                    {call.from_number || "Unknown number"}
                    {call.urgent ? <span className="ml-2 rounded-full bg-accent-strong px-2 py-0.5 text-xs text-white">Urgent</span> : null}
                  </span>
                  <span className="text-xs text-muted">{new Date(call.created_at).toLocaleString()}</span>
                </div>
                <p className="text-muted">
                  {outcomeLabel(call.outcome)}
                  {call.after_hours ? " · after hours" : ""}
                  {call.duration_seconds ? ` · ${call.duration_seconds}s` : ""}
                </p>
                {call.answers.length > 0 ? <p className="mt-1 text-ink">{call.answers.map((a) => a.text).join(" — ")}</p> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

function Settings({ info, save }: { info: VoiceStatus; save: (body: unknown) => void }) {
  const [form, setForm] = useState(info.settings);
  const set = (patch: Partial<typeof form>) => setForm({ ...form, ...patch });
  return (
    <section aria-label="Receptionist settings" className="space-y-3 rounded-3xl border border-line p-4">
      <p className="text-sm text-muted">
        Number: <span className="text-ink">{info.number || "none yet. Add it in Settings, Phone & SMS."}</span>
      </p>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.enabled} onChange={(event) => set({ enabled: event.target.checked })} />
        Answer calls with the automated receptionist
      </label>
      <label className="block text-sm">
        <span className="text-muted">Connect callers to this number (optional)</span>
        <input
          className={`${field} mt-1 w-full`}
          inputMode="tel"
          placeholder="+1 555 123 4567"
          value={form.transfer_number}
          onChange={(event) => set({ transfer_number: event.target.value })}
        />
      </label>
      <div className="flex flex-wrap gap-3 text-sm">
        <label>
          <span className="block text-muted">Opens</span>
          <input type="time" className={field} value={form.open_start} onChange={(event) => set({ open_start: event.target.value })} />
        </label>
        <label>
          <span className="block text-muted">Closes</span>
          <input type="time" className={field} value={form.open_end} onChange={(event) => set({ open_end: event.target.value })} />
        </label>
      </div>
      <fieldset className="flex flex-wrap gap-2 text-sm">
        <legend className="mb-1 text-muted">Open days ({daysLabel(form.open_days)})</legend>
        {DAYS.map(([num, label]) => (
          <label key={num} className="flex items-center gap-1">
            <input
              type="checkbox"
              checked={form.open_days.split(",").includes(num)}
              onChange={() => set({ open_days: toggleDay(form.open_days, num) })}
            />
            {label}
          </label>
        ))}
      </fieldset>
      <label className="block text-sm">
        <span className="text-muted">Greeting when open (optional)</span>
        <textarea
          className={`${field} mt-1 w-full`}
          rows={2}
          value={form.greeting}
          onChange={(event) => set({ greeting: event.target.value })}
        />
      </label>
      <label className="block text-sm">
        <span className="text-muted">Message when closed (optional)</span>
        <textarea
          className={`${field} mt-1 w-full`}
          rows={2}
          value={form.after_hours_message}
          onChange={(event) => set({ after_hours_message: event.target.value })}
        />
      </label>
      <label className="block text-sm">
        <span className="text-muted">Words that mean an emergency (connects at any hour)</span>
        <textarea
          className={`${field} mt-1 w-full`}
          rows={2}
          value={form.emergency_words}
          onChange={(event) => set({ emergency_words: event.target.value })}
        />
      </label>
      <button type="button" className={button} onClick={() => save(form)}>
        Save
      </button>
    </section>
  );
}
