"use client";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useState } from "react";
import { guessServers, serverDetail } from "./mail";

type Props = { onDone: (message: string) => void; onCancel: () => void };

const FIELD = "mt-1 w-full rounded-xl border border-line bg-transparent px-2 py-1.5 text-sm";

/** Connect any mailbox with its server names and an app password. The password goes to the server once and is stored encrypted. */
export function ImapForm({ onDone, onCancel }: Props) {
  const [address, setAddress] = useState("");
  const [password, setPassword] = useState("");
  const [username, setUsername] = useState("");
  const [imapHost, setImapHost] = useState("");
  const [smtpHost, setSmtpHost] = useState("");
  const [imapPort, setImapPort] = useState("993");
  const [smtpPort, setSmtpPort] = useState("465");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function typeAddress(value: string) {
    setAddress(value);
    if (!touched) {
      const guess = guessServers(value);
      setImapHost(guess.imap);
      setSmtpHost(guess.smtp);
    }
  }

  async function submit() {
    setBusy(true);
    setError("");
    try {
      await api("/v1/mail/imap/connect", {
        method: "POST",
        body: JSON.stringify({
          address,
          password,
          username,
          imap_host: imapHost,
          imap_port: Number(imapPort),
          smtp_host: smtpHost,
          smtp_port: Number(smtpPort),
        }),
      });
      setPassword("");
      onDone("Mailbox connected. Your recent conversations are loading.");
    } catch (caught) {
      setError((caught instanceof Error ? serverDetail(caught) : "") || "That mailbox could not be connected.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      aria-label="Connect a mailbox"
      className="grid gap-2 rounded-2xl border border-line p-3 sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (address && password) submit();
      }}
    >
      <label className="block text-sm">
        Email address
        <input className={FIELD} type="email" value={address} onChange={(event) => typeAddress(event.target.value)} autoComplete="off" />
      </label>
      <label className="block text-sm">
        App password
        <input
          className={FIELD}
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete="new-password"
        />
      </label>
      <label className="block text-sm">
        Receiving server (IMAP)
        <input
          className={FIELD}
          value={imapHost}
          onChange={(event) => {
            setTouched(true);
            setImapHost(event.target.value);
          }}
        />
      </label>
      <label className="block text-sm">
        Receiving port
        <select className={FIELD} value={imapPort} onChange={(event) => setImapPort(event.target.value)}>
          <option value="993">993 (SSL)</option>
          <option value="143">143 (STARTTLS)</option>
        </select>
      </label>
      <label className="block text-sm">
        Sending server (SMTP)
        <input
          className={FIELD}
          value={smtpHost}
          onChange={(event) => {
            setTouched(true);
            setSmtpHost(event.target.value);
          }}
        />
      </label>
      <label className="block text-sm">
        Sending port
        <select className={FIELD} value={smtpPort} onChange={(event) => setSmtpPort(event.target.value)}>
          <option value="465">465 (SSL)</option>
          <option value="587">587 (STARTTLS)</option>
        </select>
      </label>
      <label className="block text-sm sm:col-span-2">
        Username (leave blank to use the email address)
        <input className={FIELD} value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="off" />
      </label>
      <p className="text-muted sm:col-span-2">
        Use an app password from your mail provider, not your main password. It is kept encrypted and you can disconnect at any time.
      </p>
      {error ? (
        <p role="alert" className="rounded-xl border border-dashed border-ink/50 px-2 py-1 text-sm sm:col-span-2">
          {error}
        </p>
      ) : null}
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" size="sm" disabled={busy || !address || !password}>
          {busy ? "Checking…" : "Connect mailbox"}
        </Button>
        <Button type="button" size="sm" variant="outline" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
