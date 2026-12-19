import { usd } from "../format";
import type { InvoiceEvent, Payment } from "../types";

export function Timeline({ events }: { events: InvoiceEvent[] }) {
  if (events.length === 0) return null;
  return (
    <section aria-label="History">
      <h3 className="mb-1 text-xs font-medium text-muted">History</h3>
      <ol className="space-y-1.5 border-l border-line pl-3">
        {events.map((event, index) => (
          <li key={`${event.createdAt}-${index}`} className="text-xs">
            <span className="font-medium">{event.event}</span>
            <span className="text-muted">
              {" "}
              · {event.automated ? "Automatic" : (event.actor ?? "You")} · {event.createdAt.slice(0, 10)}
            </span>
            {event.detail ? <span className="block text-muted">{event.detail}</span> : null}
          </li>
        ))}
      </ol>
    </section>
  );
}

export function PaymentList({ payments }: { payments: Payment[] }) {
  if (payments.length === 0) return null;
  return (
    <section aria-label="Payments">
      <h3 className="mb-1 text-xs font-medium text-muted">Payments</h3>
      <ul className="space-y-1 text-sm">
        {payments.map((payment) => (
          <li key={payment.id} className="flex justify-between gap-2">
            <span>
              {payment.kind[0].toUpperCase() + payment.kind.slice(1)} · {payment.method || "other"} ·{" "}
              {payment.receivedOn ?? payment.createdAt.slice(0, 10)}
              {payment.status === "failed" ? " · failed" : ""}
            </span>
            <span className={`tabular-nums ${payment.status === "failed" ? "line-through" : ""}`}>{usd(payment.amount)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
