"use client";

import { api } from "@/lib/api";
import { useState } from "react";

type Result = { sent: boolean; reason: string };

/** Confirm writes a consent-checked row. It does not place a live SMS, email, or call. */
export function SendConfirm({
  initial,
  onClose,
}: {
  initial: { channel: string; body: string };
  onClose: () => void;
}) {
  const [channel, setChannel] = useState(initial.channel || "sms");
  const [address, setAddress] = useState("");
  const [body, setBody] = useState(initial.body);
  const [confirm, setConfirm] = useState(false);
  const [result, setResult] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setResult("");
    if (!confirm) {
      setResult("Check confirm before anything can go out.");
      return;
    }
    setPending(true);
    try {
      const saved = await api<Result>("/v1/assistant/outbound", {
        method: "POST",
        body: JSON.stringify({ channel, address, body, confirm: true }),
      });
      setResult(saved.reason);
    } catch {
      setResult("That send was refused. Nothing was sent.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="glass-tile space-y-2 rounded-3xl p-3" aria-label="Review and send">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium">Review & send</p>
          <p className="text-xs text-muted">
            Nothing goes out until you confirm. A contact with no grant for that channel is not contacted. This records the message. It does
            not place a live text, email, or call.
          </p>
        </div>
        <button type="button" className="text-sm text-muted" onClick={onClose}>
          Close
        </button>
      </div>
      <div className="flex flex-wrap gap-2">
        <select
          aria-label="Channel"
          value={channel}
          onChange={(event) => setChannel(event.target.value)}
          className="rounded-full border border-ink/15 bg-transparent px-3 py-1 text-sm"
        >
          <option value="sms">Text</option>
          <option value="email">Email</option>
          <option value="voice">Call</option>
        </select>
        <input
          aria-label="Address"
          value={address}
          onChange={(event) => setAddress(event.target.value)}
          placeholder="Phone or email"
          className="min-w-0 flex-1 rounded-full border border-ink/15 bg-transparent px-3 py-1 text-sm"
        />
      </div>
      <textarea
        aria-label="Message to send"
        value={body}
        onChange={(event) => setBody(event.target.value)}
        placeholder="Draft the message"
        className="min-h-16 w-full rounded-2xl border border-ink/15 bg-transparent px-3 py-2 text-sm"
      />
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={confirm} onChange={(event) => setConfirm(event.target.checked)} />I confirm this send
      </label>
      <button type="submit" disabled={pending} className="rounded-full bg-accent-strong px-3 py-1.5 text-sm text-white disabled:opacity-50">
        Confirm send
      </button>
      {result ? <p className="text-sm text-muted">{result}</p> : null}
    </form>
  );
}
