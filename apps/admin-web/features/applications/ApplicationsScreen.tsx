"use client";

import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import { APPLICATION_STATUSES, type ApplicationRow, type ApplicationStatus } from "../signup/view";

const FIELD = "min-h-10 rounded-xl border border-line bg-[var(--card)] px-3 text-sm";

/** For the platform admin: everyone who filled in the get-started form, with a status and a note for each. */
export function ApplicationsScreen() {
  const [rows, setRows] = useState<ApplicationRow[] | null>(null);
  const [filter, setFilter] = useState<ApplicationStatus | "">("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<{ applications: ApplicationRow[] }>(`/v1/platform/applications${filter ? `?status=${filter}` : ""}`)
      .then((data) => {
        setRows(data.applications);
        setError("");
      })
      .catch(() => setError("Applications are for the platform admin."));
  }, [filter]);
  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="display text-4xl">Applications</h1>
      <p className="text-sm text-muted">
        People who filled in the get-started page. A company is created only when you press the button on its card.
      </p>
      <label className="flex items-center gap-2 text-sm">
        Show
        <select className={FIELD} value={filter} onChange={(event) => setFilter(event.target.value as ApplicationStatus | "")}>
          <option value="">All</option>
          {APPLICATION_STATUSES.map((status) => (
            <option key={status}>{status}</option>
          ))}
        </select>
      </label>
      {error ? <p className="text-sm text-muted">{error}</p> : null}
      {rows?.length === 0 ? <p className="text-sm text-muted">No applications yet.</p> : null}
      <ul className="space-y-3">
        {(rows ?? []).map((row) => (
          <ApplicationCard key={`${row.id}-${row.status}-${row.notes}`} row={row} onSaved={load} />
        ))}
      </ul>
    </div>
  );
}

function ApplicationCard({ row, onSaved }: { row: ApplicationRow; onSaved: () => void }) {
  const [status, setStatus] = useState<ApplicationStatus>(row.status);
  const [notes, setNotes] = useState(row.notes);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState("");
  const [made, setMade] = useState<{ owner_email: string; temporary_password: string; emailed?: boolean } | null>(null);

  async function createCompany() {
    setSaving(true);
    setProblem("");
    try {
      setMade(await api(`/v1/platform/applications/${row.id}/create-company`, { method: "POST" }));
    } catch {
      setProblem("Could not create the company. It may already exist, or that email already has an account.");
    } finally {
      setSaving(false);
    }
  }

  async function save() {
    setSaving(true);
    setProblem("");
    try {
      await api(`/v1/platform/applications/${row.id}`, { method: "PUT", body: JSON.stringify({ status, notes }) });
      onSaved();
    } catch {
      setProblem("Could not save that.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <li className="glass-card space-y-3 rounded-3xl p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">{row.company_name}</h2>
        <span className="text-xs text-muted">{new Date(row.created_at).toLocaleString()}</span>
      </div>
      <p className="text-sm">
        {row.contact_name} ·{" "}
        <a className="underline" href={`mailto:${row.email}`}>
          {row.email}
        </a>
        {row.phone ? ` · ${row.phone}` : ""}
      </p>
      <p className="text-sm text-muted">{[row.industry, row.team_size, row.timezone].filter(Boolean).join(" · ") || "No details given"}</p>
      {row.wants ? <p className="whitespace-pre-line text-sm">{row.wants}</p> : null}
      {row.current_tools ? <p className="text-sm text-muted">Uses today: {row.current_tools}</p> : null}
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="Status"
          className={FIELD}
          value={status}
          onChange={(event) => setStatus(event.target.value as ApplicationStatus)}
        >
          {APPLICATION_STATUSES.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <input
          aria-label="Notes"
          className={`${FIELD} min-w-0 flex-1`}
          value={notes}
          placeholder="Notes"
          onChange={(event) => setNotes(event.target.value)}
        />
        <button
          type="button"
          disabled={saving}
          onClick={() => void save()}
          className="min-h-10 rounded-full bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-50"
        >
          Save
        </button>
      </div>
      {row.tenant_id && !made ? <p className="text-sm font-medium">Company created. The owner can sign in.</p> : null}
      {!row.tenant_id && !made ? (
        <button
          type="button"
          disabled={saving}
          onClick={() => void createCompany()}
          className="min-h-10 rounded-full bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-50"
        >
          Create company and owner login
        </button>
      ) : null}
      {made ? (
        <output className="block rounded-2xl border border-line p-3 text-sm">
          <p className="font-medium">
            {made.emailed
              ? `Company created. These details were emailed to ${made.owner_email}.`
              : "Company created. Email is not set up, so send these to the owner yourself."}{" "}
            The password is shown only once.
          </p>
          <p>Email: {made.owner_email}</p>
          <p>
            Temporary password: <code className="font-mono">{made.temporary_password}</code>
          </p>
        </output>
      ) : null}
      {problem ? <p className="text-sm">{problem}</p> : null}
    </li>
  );
}
