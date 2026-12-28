"use client";

import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import { type AutomationSettings, DEFAULT_AUTOMATION, automationProblem, offsetsText, parseOffsets } from "./automation-form";

const field = "min-w-0 rounded-2xl border border-line bg-transparent px-3 py-2 text-sm";
const button = "rounded-full bg-accent-strong px-4 py-2 text-sm text-white disabled:opacity-50";

function readable(error: unknown): string {
  const text = error instanceof Error ? error.message : "That did not work";
  try {
    return (JSON.parse(text) as { detail?: string }).detail ?? text;
  } catch {
    return text;
  }
}

/** Owner settings for briefing times, appointment reminders, and the automatic send window. */
export function AutomationScheduleForm() {
  const { session } = useSession();
  const owner = session.role === "owner";
  const [form, setForm] = useState<AutomationSettings>(DEFAULT_AUTOMATION);
  const [offsets, setOffsets] = useState(offsetsText(DEFAULT_AUTOMATION.appointment_reminder_offsets_hours));
  const [note, setNote] = useState("");
  const [ready, setReady] = useState(false);

  const load = useCallback(() => {
    if (!owner) return;
    api<AutomationSettings>("/v1/automation/settings")
      .then((row) => {
        setForm({ ...DEFAULT_AUTOMATION, ...row });
        setOffsets(offsetsText(row.appointment_reminder_offsets_hours ?? DEFAULT_AUTOMATION.appointment_reminder_offsets_hours));
        setReady(true);
      })
      .catch((error: unknown) => setNote(readable(error)));
  }, [owner]);

  useEffect(() => {
    load();
  }, [load]);

  if (!owner) return null;

  async function save() {
    const problem = automationProblem(form, offsets);
    if (problem) {
      setNote(problem);
      return;
    }
    setNote("");
    try {
      const saved = await api<AutomationSettings & { message?: string }>("/v1/automation/settings", {
        method: "PUT",
        body: JSON.stringify({ ...form, appointment_reminder_offsets_hours: parseOffsets(offsets) }),
      });
      setForm({ ...DEFAULT_AUTOMATION, ...saved });
      setOffsets(offsetsText(saved.appointment_reminder_offsets_hours));
      setNote(saved.message ?? "Automation schedule saved");
    } catch (error) {
      setNote(readable(error));
    }
  }

  const setHour = (name: keyof AutomationSettings) => (event: { target: { value: string } }) =>
    setForm({ ...form, [name]: Number(event.target.value) });

  return (
    <section aria-label="Automation Schedule and Reminders" className="glass-tile space-y-3 rounded-3xl p-5">
      <h2 className="text-base font-medium text-ink">Automation Schedule & Reminders</h2>
      <p className="text-sm text-muted">
        Briefings follow this company&apos;s clock. Appointment reminders and other automatic customer texts send only inside the send
        window, 9:00 AM to 7:00 PM by default.
      </p>
      {note ? <output className="block text-sm text-ink">{note}</output> : null}
      {ready ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-sm text-muted">
            Time zone
            <input
              value={form.timezone}
              onChange={(event) => setForm({ ...form, timezone: event.target.value })}
              className={`${field} w-full`}
            />
          </label>
          <label className="space-y-1 text-sm text-muted">
            Morning briefing hour
            <input
              type="number"
              min={0}
              max={23}
              value={form.morning_briefing_hour}
              onChange={setHour("morning_briefing_hour")}
              className={`${field} w-full`}
            />
          </label>
          <label className="space-y-1 text-sm text-muted">
            Evening briefing hour
            <input
              type="number"
              min={0}
              max={23}
              value={form.evening_briefing_hour}
              onChange={setHour("evening_briefing_hour")}
              className={`${field} w-full`}
            />
          </label>
          <label className="space-y-1 text-sm text-muted">
            Reminder hours before the appointment
            <input value={offsets} onChange={(event) => setOffsets(event.target.value)} placeholder="24, 2" className={`${field} w-full`} />
          </label>
          <label className="space-y-1 text-sm text-muted">
            Send window start hour
            <input
              type="number"
              min={0}
              max={23}
              value={form.send_window_start_hour}
              onChange={setHour("send_window_start_hour")}
              className={`${field} w-full`}
            />
          </label>
          <label className="space-y-1 text-sm text-muted">
            Send window end hour
            <input
              type="number"
              min={0}
              max={23}
              value={form.send_window_end_hour}
              onChange={setHour("send_window_end_hour")}
              className={`${field} w-full`}
            />
          </label>
        </div>
      ) : (
        <p className="text-sm text-muted">Loading the automation schedule.</p>
      )}
      <label className="flex items-center gap-2 text-sm text-ink">
        <input
          type="checkbox"
          checked={form.briefings_enabled}
          onChange={(event) => setForm({ ...form, briefings_enabled: event.target.checked })}
        />
        Daily briefings
      </label>
      <label className="flex items-center gap-2 text-sm text-ink">
        <input
          type="checkbox"
          checked={form.appointment_reminders_enabled}
          onChange={(event) => setForm({ ...form, appointment_reminders_enabled: event.target.checked })}
        />
        Appointment reminder texts
      </label>
      <button type="button" className={button} onClick={() => void save()} disabled={!ready}>
        Save schedule
      </button>
    </section>
  );
}
