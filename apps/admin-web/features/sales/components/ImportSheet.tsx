"use client";

import { useState } from "react";

type Preview = {
  headers: string[];
  mapping: Record<string, string>;
  row_count: number;
  error_count?: number;
  rows: { row: number; outcome: string; message: string; claim: string }[];
  batch_id?: string;
};

const WORDS: Record<string, string> = {
  valid: "Ready",
  error: "Needs a fix",
  duplicate: "Already here",
  conflict: "Time clash",
  imported: "Saved",
  skipped: "Skipped",
};

export function ImportSheet() {
  const [file, setFile] = useState<File | null>(null);
  const [target, setTarget] = useState("leads");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [notice, setNotice] = useState("");

  async function send(path: string) {
    if (!file) return;
    const body = new FormData();
    body.set("file", file);
    body.set("target", target);
    body.set("mapping", JSON.stringify(preview?.mapping ?? {}));
    const response = await fetch(`/api/backend/v1/imports/${path}`, { method: "POST", body });
    const payload = (await response.json()) as Preview & { detail?: string; batch_id?: string; imported?: number };
    if (!response.ok) {
      setNotice(typeof payload.detail === "string" ? payload.detail : "Could not read that file.");
      return;
    }
    setPreview(payload);
    setNotice(path === "dry-run" ? "Nothing was saved. Review the rows, then save." : "");
  }

  async function commit() {
    if (!preview?.batch_id) return;
    const response = await fetch("/api/backend/v1/imports/commit", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ batch_id: preview.batch_id }),
    });
    const payload = (await response.json()) as { detail?: string; imported?: number; replayed?: boolean };
    if (!response.ok) {
      setNotice(payload.detail || "Could not save.");
      return;
    }
    setNotice(
      payload.replayed
        ? "This file was already saved. Nothing new was added, and nobody was texted."
        : `Saved ${payload.imported ?? 0} rows. These people were not texted, emailed, or called.`,
    );
  }

  return (
    <section className="rounded-3xl border border-line glass-card p-4">
      <h2 className="text-lg font-semibold">Bring in a spreadsheet</h2>
      <a href="/import" className="text-sm underline">
        Moving from another CRM? Use the import wizard.
      </a>
      <p className="mt-1 text-sm">We show the rows before anything is saved. Imported people are not texted, emailed, or called.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <select
          aria-label="What to import"
          className="rounded-xl border border-line bg-transparent px-3 py-2 text-sm"
          value={target}
          onChange={(event) => setTarget(event.target.value)}
        >
          <option value="leads">Leads</option>
          <option value="appointments">Visits</option>
        </select>
        <input
          type="file"
          aria-label="Spreadsheet file"
          accept=".csv,.xlsx"
          className="text-sm"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <button type="button" className="rounded-full border border-line px-3 py-1 text-sm" onClick={() => send("preview")}>
          Preview
        </button>
        <button type="button" className="rounded-full border border-line px-3 py-1 text-sm" onClick={() => send("dry-run")}>
          Check
        </button>
        <button type="button" className="rounded-full border border-line px-3 py-1 text-sm" onClick={commit}>
          Save
        </button>
      </div>
      {notice ? <p className="mt-3 text-sm">{notice}</p> : null}
      {preview ? (
        <ul className="mt-3 space-y-1 text-sm">
          <li className="text-muted">
            {preview.row_count} rows{preview.error_count ? ` · ${preview.error_count} need a fix` : ""}
          </li>
          {preview.rows.map((row) => (
            <li key={row.row}>
              Row {row.row}: {WORDS[row.outcome] ?? "Needs a look"}
              {row.message ? ` — ${row.message}` : ""}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
