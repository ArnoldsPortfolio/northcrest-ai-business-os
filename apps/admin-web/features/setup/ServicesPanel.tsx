"use client";

import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";

type Conn = { provider: string; name: string; configured: boolean; connected: boolean };
type Bank = { configured: boolean; connected: boolean; last_synced: string | null };

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";

function readable(error: unknown): string {
  const text = error instanceof Error ? error.message : "That did not work";
  try {
    return (JSON.parse(text) as { detail?: string }).detail ?? text;
  } catch {
    return text;
  }
}

/** The live accounts the money side uses: QuickBooks for the books and a bank feed for matching. Owners only. */
export function ServicesPanel() {
  const list = useResource<{ items: Conn[] }>(() => api("/v1/connections"), "connections");
  const bank = useResource<Bank>(() => api("/v1/bank-feed/status"), "bank-feed");
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");

  async function run(key: string, action: () => Promise<{ message?: string; url?: string } | undefined>) {
    setBusy(key);
    setNote("");
    try {
      const result = await action();
      if (result?.url) {
        window.location.assign(result.url);
        return;
      }
      setNote(result?.message ?? "Done");
      list.reload();
      bank.reload();
    } catch (error) {
      setNote(readable(error));
    }
    setBusy("");
  }

  const post = (path: string) => () => api<{ message?: string; url?: string }>(path, { method: "POST" });
  const qb = list.data?.items.find((item) => item.provider === "quickbooks");
  const b = bank.data;
  if (!qb && !b) return null;
  return (
    <section aria-label="Money connections" className="space-y-3 rounded-3xl border border-line p-4">
      <h2 className="text-base font-medium text-ink">Books and bank</h2>
      {note ? <output className="block text-sm text-ink">{note}</output> : null}
      {qb ? (
        <div className="space-y-1 text-sm">
          <p className="font-medium text-ink">QuickBooks</p>
          <p className="text-muted">Sends sent invoices and their payments. Nothing in QuickBooks is edited or deleted.</p>
          {!qb.configured ? (
            <p className="text-muted">Not set up for this app yet. See the QuickBooks steps below.</p>
          ) : qb.connected ? (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className={button}
                disabled={busy === "qb"}
                onClick={() => run("qb", post("/v1/connections/quickbooks/sync"))}
              >
                {busy === "qb" ? "Sending…" : "Send invoices to QuickBooks"}
              </button>
              <button
                type="button"
                className="text-xs text-muted underline"
                onClick={() => run("qbx", post("/v1/connections/quickbooks/disconnect"))}
              >
                Disconnect
              </button>
            </div>
          ) : (
            <button
              type="button"
              className={button}
              disabled={busy === "qbc"}
              onClick={() => run("qbc", post("/v1/connections/quickbooks/start"))}
            >
              Connect QuickBooks
            </button>
          )}
        </div>
      ) : null}
      {b ? (
        <div className="space-y-1 text-sm">
          <p className="font-medium text-ink">Bank feed</p>
          <p className="text-muted">
            You sign in to your bank on Plaid's page, not here. Settled transactions are matched like a pasted statement.
          </p>
          {!b.configured ? (
            <p className="text-muted">Not set up for this app yet. See the Bank feed steps below.</p>
          ) : b.connected ? (
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className={button} disabled={busy === "bank"} onClick={() => run("bank", post("/v1/bank-feed/sync"))}>
                {busy === "bank" ? "Pulling…" : "Pull new transactions"}
              </button>
              {b.last_synced ? <span className="text-xs text-muted">Last pulled {new Date(b.last_synced).toLocaleString()}</span> : null}
              <button type="button" className="text-xs text-muted underline" onClick={() => run("bankx", post("/v1/bank-feed/disconnect"))}>
                Disconnect
              </button>
            </div>
          ) : (
            <button type="button" className={button} disabled={busy === "bankc"} onClick={() => run("bankc", post("/v1/bank-feed/link"))}>
              Connect your bank
            </button>
          )}
        </div>
      ) : null}
    </section>
  );
}
