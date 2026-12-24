"use client";

import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";
import { type IntakeOverview, OUTCOME_WORDS } from "./types";

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";
const field = "min-w-0 rounded-2xl border border-line bg-transparent px-3 py-2 text-sm";

function when(value: string | null): string {
  return value ? new Date(value).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "Never";
}

/** Where new leads come from: a signed webhook (forms, Zapier, Make) or Meta lead ads. */
export function LeadIntakePanel() {
  const board = useResource<IntakeOverview>(() => api("/v1/intake/sources"), "intake");
  const [label, setLabel] = useState("");
  const [kind, setKind] = useState<"webhook" | "meta">("webhook");
  const [page, setPage] = useState("");
  const [shown, setShown] = useState<{ label: string; key: string } | null>(null);
  const [note, setNote] = useState("");
  const origin = typeof window === "undefined" ? "" : window.location.origin;

  async function act(path: string, body: unknown, name: string) {
    setNote("");
    try {
      const result = await api<{ message?: string; key?: string }>(path, { method: "POST", body: JSON.stringify(body) });
      if (result.key) setShown({ label: name, key: result.key });
      else setNote(result.message ?? "Saved");
      setLabel("");
      setPage("");
      board.reload();
    } catch (error) {
      setNote(readable(error));
    }
  }

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="display text-4xl">Lead sources</h1>
        <p className="mt-1 text-sm text-muted">
          Every place a new lead can come from. Each lead lands in Sales once, even if it is sent twice.
        </p>
      </div>

      {shown ? (
        <section aria-label="New key" className="rounded-3xl border border-ink/30 glass-card p-5 text-sm">
          <p className="font-medium text-ink">Key for {shown.label}</p>
          <code className="mt-2 block break-all rounded-2xl bg-ink/5 p-3 text-xs">{shown.key}</code>
          <p className="mt-2 text-muted">Copy it now. It is shown only once; if it is lost, make a new one.</p>
          <p className="mt-2 text-muted">
            Send leads as JSON to <code>{origin}/v1/webhooks/leads</code> with the header <code>X-Intake-Key</code>. Fields: name, phone,
            email, problem, postal_code, campaign, external_id. To allow texting, send sms_consent true together with consent_text, the
            exact words the person agreed to.
          </p>
          <button type="button" className={`${button} mt-3`} onClick={() => setShown(null)}>
            I have copied it
          </button>
        </section>
      ) : null}

      <section aria-label="Sources" className="space-y-3">
        {board.data?.sources.length === 0 ? <p className="text-sm text-muted">No sources yet. Add one below.</p> : null}
        {board.data?.sources.map((item) => (
          <article key={item.id} className="glass-tile space-y-2 rounded-3xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-medium text-ink">{item.label}</h2>
              <span className="rounded-full border border-ink/15 px-2 py-0.5 text-xs text-muted">{item.active ? "On" : "Off"}</span>
            </div>
            <p className="text-sm text-muted">
              {item.kind === "meta" ? `Meta lead ads, Page ${item.page_id}` : `Signed webhook, key ends ${item.key_hint}`} · Last lead{" "}
              {when(item.last_received_at)}
            </p>
            <p className="text-sm text-muted">
              {item.created_count} added · {item.rejected_count} not added
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className={button}
                onClick={() => act(`/v1/intake/sources/${item.id}/active`, { active: !item.active }, item.label)}
              >
                {item.active ? "Turn off" : "Turn on"}
              </button>
              {item.kind === "webhook" ? (
                <button type="button" className={button} onClick={() => act(`/v1/intake/sources/${item.id}/rotate`, {}, item.label)}>
                  Make a new key
                </button>
              ) : null}
            </div>
          </article>
        ))}
      </section>

      <section aria-label="Add a source" className="glass-tile space-y-3 rounded-3xl p-5">
        <h2 className="text-base font-medium text-ink">Add a source</h2>
        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Source type"
            value={kind}
            onChange={(event) => setKind(event.target.value as "webhook" | "meta")}
            className={field}
          >
            <option value="webhook">Website form or Zapier (sends leads in automatically)</option>
            <option value="meta">Meta lead ads</option>
          </select>
          <input
            aria-label="Source name"
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            placeholder="Name, for example Spring promo"
            className={`${field} flex-1`}
          />
          {kind === "meta" ? (
            <input
              aria-label="Facebook Page ID"
              value={page}
              onChange={(event) => setPage(event.target.value)}
              placeholder="Facebook Page ID"
              className={field}
            />
          ) : null}
          <button
            type="button"
            className={button}
            disabled={label.trim().length < 2}
            onClick={() => act("/v1/intake/sources", { kind, label, page_id: page }, label)}
          >
            Add
          </button>
        </div>
        {kind === "meta" && board.data && !board.data.meta_ready ? (
          <p className="text-sm text-muted">
            Meta is not connected yet. Pages can be added now, but no leads arrive until the app secret, verify token and page token are
            set.
          </p>
        ) : null}
        {note ? <output className="block text-sm text-ink">{note}</output> : null}
      </section>

      <section aria-label="Recent leads received" className="space-y-2">
        <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Recent activity</h2>
        {board.data?.events.length === 0 ? <p className="text-sm text-muted">Nothing has arrived yet.</p> : null}
        <ul className="space-y-2">
          {board.data?.events.map((event) => (
            <li key={event.id} className="glass-tile flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-3 text-sm">
              <span>
                <span className="font-medium text-ink">{OUTCOME_WORDS[event.outcome]}</span>
                <span className="text-muted"> · {event.source_label ?? "Unknown source"}</span>
                {event.reason ? <span className="block text-muted">{event.reason}</span> : null}
              </span>
              <span className="text-xs text-muted">{when(event.created_at)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function readable(error: unknown): string {
  const text = error instanceof Error ? error.message : "That did not work";
  try {
    const parsed = JSON.parse(text) as { detail?: string };
    return parsed.detail ?? text;
  } catch {
    return text;
  }
}
