import type { SmsBlock } from "./types";

export function SmsSection({ sms }: { sms: SmsBlock }) {
  const rating = sms.feedback_average == null ? "none yet" : String(sms.feedback_average);
  return (
    <section className="space-y-3 rounded-2xl border border-line glass-card p-4">
      <h2 className="text-lg font-medium">SMS and appointment reminders</h2>
      <p className="text-sm text-muted">Counts cover the last 7 days. Feedback is the desk total, with no note text.</p>
      <ul className="grid gap-2 sm:grid-cols-3">
        <Count label="Inbound texts" value={sms.inbound} />
        <Count label="Outbound texts" value={sms.outbound} />
        <Count label="Delivered" value={sms.delivered} />
        <Count label="Blocked" value={sms.blocked} />
        <Count label="Failed" value={sms.failed} />
        <Count label="Quiet-hours deferrals" value={sms.quiet_hours_deferred} />
        <Count label="Reminders sent" value={sms.reminders_sent} />
        <Count label="Reminders failed" value={sms.reminders_failed} />
        <Count label="Reminder holds" value={sms.reminder_holds} />
      </ul>
      <p className="text-sm">
        Desk feedback: {sms.feedback_count} notes, average rating {rating}.
      </p>
    </section>
  );
}

function Count({ label, value }: { label: string; value: number }) {
  return (
    <li className="rounded-xl border border-line px-3 py-2">
      <p className="text-sm text-muted">{label}</p>
      <p className="text-xl font-medium">{value}</p>
    </li>
  );
}
