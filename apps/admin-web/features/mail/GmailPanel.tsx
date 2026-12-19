"use client";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useEffect, useState } from "react";
import { type Account, serverDetail } from "./mail";

type Props = {
  accounts: Account[];
  onChanged: (message: string) => void;
};

/** Connect, sync and disconnect real Gmail inboxes. Google handles the sign-in; no password passes through this app. */
export function GmailPanel({ accounts, onChanged }: Props) {
  const [configured, setConfigured] = useState<boolean | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const gmail = accounts.filter((account) => account.provider === "gmail");

  useEffect(() => {
    api<{ configured: boolean }>("/v1/mail/gmail/status")
      .then((result) => setConfigured(result.configured))
      .catch(() => setConfigured(null));
  }, []);

  async function run(key: string, path: string, done: string) {
    setBusy(key);
    setError("");
    try {
      await api(path, { method: "POST", body: "{}" });
      onChanged(done);
    } catch (caught) {
      const detail = caught instanceof Error ? serverDetail(caught) : "";
      setError(detail || "That did not work. Try again in a minute.");
      onChanged("");
    } finally {
      setBusy("");
    }
  }

  async function connect() {
    setBusy("connect");
    setError("");
    try {
      const result = await api<{ url: string }>("/v1/mail/gmail/start", { method: "POST", body: "{}" });
      window.location.assign(result.url);
    } catch (caught) {
      const detail = caught instanceof Error ? serverDetail(caught) : "";
      setError(detail || "Gmail could not be started.");
      setBusy("");
    }
  }

  return (
    <section aria-label="Gmail" className="space-y-2 rounded-2xl border border-line px-3 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-medium">Gmail</h2>
        <Button size="sm" variant="outline" onClick={connect} disabled={busy === "connect" || configured === false}>
          {gmail.length ? "Connect another Gmail" : "Connect Gmail"}
        </Button>
      </div>
      {configured === false ? (
        <p className="text-muted">Gmail is not set up for this app yet. An owner can finish it under Settings, Setup.</p>
      ) : null}
      <p className="text-muted">
        Connecting lets this app read your recent Gmail conversations (about 30 days) and send replies you write here, from your address.
        You can disconnect at any time. [Placeholder: counsel to review this consent wording]
      </p>
      {error ? (
        <p role="alert" className="rounded-xl border border-dashed border-ink/50 px-2 py-1">
          {error}
        </p>
      ) : null}
      <ul className="space-y-1">
        {gmail.map((account) => (
          <li key={account.id} className="flex flex-wrap items-center gap-2">
            <span className="min-w-0 flex-1 truncate">
              {account.address} ·{" "}
              {account.disconnected
                ? "disconnected"
                : account.last_synced_at
                  ? `synced ${new Date(account.last_synced_at).toLocaleString()}`
                  : "not synced yet"}
            </span>
            {account.disconnected ? null : (
              <Button
                size="sm"
                variant="outline"
                disabled={busy === `sync-${account.id}`}
                onClick={() => run(`sync-${account.id}`, `/v1/mail/accounts/${account.id}/sync`, "Gmail synced")}
              >
                Sync now
              </Button>
            )}
            {account.disconnected ? null : (
              <Button
                size="sm"
                variant="outline"
                disabled={busy === `off-${account.id}`}
                onClick={() => run(`off-${account.id}`, `/v1/mail/accounts/${account.id}/disconnect`, "Gmail disconnected")}
              >
                Disconnect
              </Button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
