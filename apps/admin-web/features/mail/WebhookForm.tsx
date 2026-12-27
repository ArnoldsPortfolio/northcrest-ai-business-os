"use client";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useState } from "react";
import { serverDetail } from "./mail";

type Made = { key: string; endpoint: string; message: string };
type Props = { onDone: (message: string) => void; onCancel: () => void };

const FIELD = "mt-1 min-h-11 w-full rounded-xl border border-line bg-transparent px-3 py-2 text-sm";

/** Make an inbox that receives forwarded email. The key is shown once, so the screen stays open until the owner has copied it. */
export function WebhookForm({ onDone, onCancel }: Props) {
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [made, setMade] = useState<Made | null>(null);
  const [copied, setCopied] = useState("");

  async function submit() {
    setBusy(true);
    setError("");
    try {
      setMade(await api<Made>("/v1/mail/webhook/connect", { method: "POST", body: JSON.stringify({ address }) }));
    } catch (caught) {
      setError((caught instanceof Error ? serverDetail(caught) : "") || "That inbox could not be made.");
    } finally {
      setBusy(false);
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

  if (made)
    return (
      <KeyCard
        made={made}
        copied={copied}
        onCopy={copy}
        onDone={() => onDone("Inbox added. New email posted with the key will show up here.")}
      />
    );
  return (
    <form
      aria-label="Forward email in"
      className="space-y-2 rounded-2xl border border-line p-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (address) submit();
      }}
    >
      <label className="block text-sm">
        The address your customers write to
        <input
          className={FIELD}
          type="email"
          value={address}
          onChange={(event) => setAddress(event.target.value)}
          placeholder="office@yourcompany.com"
        />
      </label>
      <p className="text-sm text-muted">
        You get a web address and a key. Point any email forwarding service at them (Zapier, Postmark, Mailgun, SendGrid) and each email
        shows up here. This kind of inbox receives mail only. Replies go from your own mail app.
      </p>
      {error ? (
        <p role="alert" className="rounded-xl border border-dashed border-ink/50 px-2 py-1 text-sm">
          {error}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button type="submit" size="sm" className="min-h-10" disabled={busy || !address}>
          {busy ? "Making…" : "Make inbox"}
        </Button>
        <Button type="button" size="sm" variant="outline" className="min-h-10" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

export function KeyCard({
  made,
  copied,
  onCopy,
  onDone,
}: {
  made: Made;
  copied: string;
  onCopy: (what: string, text: string) => void;
  onDone: () => void;
}) {
  return (
    <div className="space-y-2 rounded-2xl border border-line p-3 text-sm" aria-label="Your inbox key">
      <p className="font-medium">{made.message}</p>
      <p>
        Web address
        <code className="mt-1 block break-all rounded-xl border border-line px-3 py-2">{made.endpoint}</code>
      </p>
      <p>
        Key
        <code className="mt-1 block break-all rounded-xl border border-line px-3 py-2">{made.key}</code>
      </p>
      <p className="text-muted">
        Send each email as JSON with the key in an <code>x-mail-key</code> header: from, to, subject, text, and optionally message_id and
        date.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="outline" className="min-h-10" onClick={() => onCopy("key", made.key)}>
          {copied === "key" ? "Key copied" : "Copy key"}
        </Button>
        <Button type="button" size="sm" variant="outline" className="min-h-10" onClick={() => onCopy("url", made.endpoint)}>
          {copied === "url" ? "Address copied" : "Copy address"}
        </Button>
        <Button type="button" size="sm" className="min-h-10" onClick={onDone}>
          I saved the key
        </Button>
      </div>
    </div>
  );
}
