"use client";

import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";

type Row = {
  tenant_id: string;
  company_name: string;
  number_type: string | null;
  provisioned_phone_number: string;
  legal_business_name: string;
  ein_last4: string;
  registration_status: string;
  rejection_reason: string;
};

const FIELD = "min-h-10 rounded-xl border border-line bg-[var(--card)] px-3 text-sm";
const STATUSES = ["submitted", "in_review", "approved", "rejected"] as const;

/** Platform admin override when a carrier decision needs to be recorded by hand. */
export function SmsRegistrationAdmin() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<{ items: Row[] }>("/v1/platform/sms-onboarding")
      .then((data) => {
        setRows(data.items);
        setError("");
      })
      .catch(() => setError("Texting registrations are for the platform admin."));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <section aria-label="Texting registrations" className="space-y-3">
      <h2 className="text-base font-medium text-ink">Texting registrations</h2>
      <p className="text-sm text-muted">Carrier status for companies that asked for a number. EIN is shown only as the last four digits.</p>
      {error ? <p className="text-sm text-muted">{error}</p> : null}
      {rows?.length === 0 ? <p className="text-sm text-muted">No registrations yet.</p> : null}
      <ul className="space-y-3">
        {(rows ?? []).map((row) => (
          <RegistrationCard key={row.tenant_id} row={row} onSaved={load} />
        ))}
      </ul>
    </section>
  );
}

function RegistrationCard({ row, onSaved }: { row: Row; onSaved: () => void }) {
  const [status, setStatus] = useState(row.registration_status);
  const [reason, setReason] = useState(row.rejection_reason);
  const [note, setNote] = useState("");

  async function save() {
    setNote("");
    try {
      await api(`/v1/platform/sms-onboarding/${row.tenant_id}`, {
        method: "PUT",
        body: JSON.stringify({ registration_status: status, rejection_reason: reason }),
      });
      onSaved();
    } catch {
      setNote("Could not save that status.");
    }
  }

  return (
    <li className="glass-tile space-y-2 rounded-3xl p-4 text-sm">
      <p className="font-medium text-ink">{row.company_name}</p>
      <p className="text-muted">
        {row.legal_business_name || "No legal name"} · {row.provisioned_phone_number || "No number"} · EIN ending {row.ein_last4 || "—"}
      </p>
      <div className="flex flex-wrap gap-2">
        <select className={FIELD} value={status} onChange={(event) => setStatus(event.target.value)}>
          {STATUSES.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <input className={FIELD} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Rejection reason" />
        <button type="button" className="rounded-full bg-accent-strong px-4 py-2 text-sm text-white" onClick={save}>
          Save status
        </button>
      </div>
      {note ? <p className="text-muted">{note}</p> : null}
    </li>
  );
}
