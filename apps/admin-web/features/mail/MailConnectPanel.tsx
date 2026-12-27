"use client";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useEffect, useState } from "react";
import { ImapForm } from "./ImapForm";
import { KeyCard, WebhookForm } from "./WebhookForm";
import { type Account, serverDetail } from "./mail";

type Props = {
  accounts: Account[];
  onChanged: (message: string) => void;
};

const PROVIDERS = [
  { key: "gmail", name: "Gmail" },
  { key: "outlook", name: "Outlook" },
] as const;

const LABELS: Record<string, string> = { gmail: "Gmail", outlook: "Outlook", imap: "IMAP", webhook: "Email forwarding" };

/** Connect, sync and disconnect real Gmail and Outlook inboxes. The provider handles the sign-in; no password passes through this app. */
export function MailConnectPanel({ accounts, onChanged }: Props) {
  const [configured, setConfigured] = useState<Record<string, boolean | null>>({ gmail: null, outlook: null });
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [form, setForm] = useState(false);
  const [hook, setHook] = useState(false);
  const [fresh, setFresh] = useState<{ key: string; endpoint: string; message: string } | null>(null);
  const [copied, setCopied] = useState("");
  const connected = accounts.filter((account) => ["gmail", "outlook", "imap", "webhook"].includes(account.provider));

  useEffect(() => {
    for (const { key } of PROVIDERS) {
      api<{ configured: boolean }>(`/v1/mail/${key}/status`)
        .then((result) => setConfigured((current) => ({ ...current, [key]: result.configured })))
        .catch(() => undefined);
    }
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

  async function newKey(id: string) {
    setBusy(`key-${id}`);
    setError("");
    try {
      setFresh(await api(`/v1/mail/webhook/${id}/rotate`, { method: "POST", body: "{}" }));
    } catch (caught) {
      setError((caught instanceof Error ? serverDetail(caught) : "") || "A new key could not be made.");
    } finally {
      setBusy("");
    }
  }

  async function copy(what: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(what);
    } catch {
      setCopied("");
    }
  }

  async function connect(provider: string, name: string) {
    setBusy(`connect-${provider}`);
    setError("");
    try {
      const result = await api<{ url: string }>(`/v1/mail/${provider}/start`, { method: "POST", body: "{}" });
      window.location.assign(result.url);
    } catch (caught) {
      const detail = caught instanceof Error ? serverDetail(caught) : "";
      setError(detail || `${name} could not be started.`);
      setBusy("");
    }
  }

  return (
    <section aria-label="Connected inboxes" className="space-y-2 rounded-2xl border border-line px-3 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-medium">Connect an inbox</h2>
        {PROVIDERS.map(({ key, name }) => (
          <Button
            key={key}
            size="sm"
            variant="outline"
            onClick={() => connect(key, name)}
            disabled={busy === `connect-${key}` || configured[key] === false}
          >
            {connected.some((account) => account.provider === key) ? `Connect another ${name}` : `Connect ${name}`}
          </Button>
        ))}
        <Button size="sm" variant="outline" onClick={() => setForm(true)} disabled={form}>
          Connect another mailbox
        </Button>
        <Button size="sm" variant="outline" onClick={() => setHook(true)} disabled={hook}>
          Forward email in
        </Button>
      </div>
      {hook ? (
        <WebhookForm
          onCancel={() => setHook(false)}
          onDone={(message) => {
            setHook(false);
            onChanged(message);
          }}
        />
      ) : null}
      {fresh ? (
        <KeyCard
          made={fresh}
          copied={copied}
          onCopy={copy}
          onDone={() => {
            setFresh(null);
            onChanged("New key saved. The old key no longer works.");
          }}
        />
      ) : null}
      {form ? (
        <ImapForm
          onCancel={() => setForm(false)}
          onDone={(message) => {
            setForm(false);
            onChanged(message);
          }}
        />
      ) : null}
      {PROVIDERS.filter(({ key }) => configured[key] === false).map(({ key, name }) => (
        <p key={key} className="text-muted">
          {name} is not set up for this app yet. An owner can finish it under Settings, Setup.
        </p>
      ))}
      <p className="text-muted">
        Connecting lets this app read your recent conversations (about 30 days) and send replies you write here, from your address. You can
        disconnect at any time. [Placeholder: counsel to review this consent wording]
      </p>
      {error ? (
        <p role="alert" className="rounded-xl border border-dashed border-ink/50 px-2 py-1">
          {error}
        </p>
      ) : null}
      <ul className="space-y-1">
        {connected.map((account) => (
          <li key={account.id} className="flex flex-wrap items-center gap-2">
            <span className="min-w-0 flex-1 truncate">
              {account.address} ({LABELS[account.provider] ?? account.provider}) ·{" "}
              {account.disconnected
                ? "disconnected"
                : account.provider === "webhook"
                  ? account.last_synced_at
                    ? `last email ${new Date(account.last_synced_at).toLocaleString()}`
                    : "waiting for the first email"
                  : account.last_synced_at
                    ? `synced ${new Date(account.last_synced_at).toLocaleString()}`
                    : "not synced yet"}
            </span>
            {account.provider === "webhook" ? (
              <Button size="sm" variant="outline" disabled={busy === `key-${account.id}`} onClick={() => newKey(account.id)}>
                {account.disconnected ? "Make a new key" : "New key"}
              </Button>
            ) : null}
            {account.disconnected || account.provider === "webhook" ? null : (
              <Button
                size="sm"
                variant="outline"
                disabled={busy === `sync-${account.id}`}
                onClick={() => run(`sync-${account.id}`, `/v1/mail/accounts/${account.id}/sync`, "Mailbox synced")}
              >
                Sync now
              </Button>
            )}
            {account.disconnected ? null : (
              <Button
                size="sm"
                variant="outline"
                disabled={busy === `off-${account.id}`}
                onClick={() => run(`off-${account.id}`, `/v1/mail/accounts/${account.id}/disconnect`, "Mailbox disconnected")}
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
