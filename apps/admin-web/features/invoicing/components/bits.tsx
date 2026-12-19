"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AlertTriangle, X } from "lucide-react";
import { useState } from "react";
import { PAYABLE_LABEL, RECEIVABLE_LABEL } from "../format";
import type { Flag, PayableState, ReceivableState } from "../types";

export function ReceivableBadge({ state }: { state: ReceivableState }) {
  const tone =
    state === "overdue" || state === "disputed" ? "bad" : state === "paid" ? "good" : state === "partially_paid" ? "warn" : "neutral";
  return <Badge tone={tone}>{RECEIVABLE_LABEL[state]}</Badge>;
}

export function PayableBadge({ state }: { state: PayableState }) {
  const tone =
    state === "overdue" || state === "blocked" ? "bad" : state === "paid" ? "good" : state === "awaiting_approval" ? "warn" : "neutral";
  return <Badge tone={tone}>{PAYABLE_LABEL[state]}</Badge>;
}

export function FlagBadges({ flags }: { flags: Flag[] }) {
  if (flags.length === 0) return null;
  return (
    <span className="flex flex-wrap gap-1">
      {flags.map((flag) => (
        <Badge key={flag.key} tone="warn" title={flag.detail}>
          <AlertTriangle size={10} aria-hidden /> {flag.label}
        </Badge>
      ))}
    </span>
  );
}

export function Notice({ text, onClose }: { text: string; onClose: () => void }) {
  if (!text) return null;
  return (
    <p role="status" className="mb-3 flex items-center justify-between gap-3 rounded-2xl border border-line bg-ink/5 px-4 py-2 text-sm">
      <span>{text}</span>
      <button type="button" aria-label="Dismiss" onClick={onClose} className="rounded-lg p-1 text-muted hover:text-ink">
        <X size={14} />
      </button>
    </p>
  );
}

/** Runs one action with a pending state and shows a plain error under it. */
export function useAction() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  async function run<T>(task: () => Promise<T>): Promise<T | null> {
    setPending(true);
    setError("");
    try {
      return await task();
    } catch (caught) {
      setError(readError(caught));
      return null;
    } finally {
      setPending(false);
    }
  }
  return { pending, error, run, clear: () => setError("") };
}

export function readError(caught: unknown): string {
  const raw = caught instanceof Error ? caught.message : "That did not work";
  try {
    const parsed = JSON.parse(raw) as { detail?: string };
    if (typeof parsed.detail === "string") return parsed.detail;
  } catch {
    // not JSON: use the text as is
  }
  return raw;
}

export function ErrorLine({ text }: { text: string }) {
  return text ? (
    <p role="alert" className="text-sm text-ink">
      {text}
    </p>
  ) : null;
}

export function Collapse({ label, children, open }: { label: string; children: React.ReactNode; open?: boolean }) {
  const [shown, setShown] = useState(!!open);
  return (
    <div className="rounded-2xl border border-line p-3">
      <Button
        type="button"
        variant="ghost"
        size="sm"
        aria-expanded={shown}
        onClick={() => setShown(!shown)}
        className="w-full justify-between"
      >
        {label}
        <span aria-hidden>{shown ? "–" : "+"}</span>
      </Button>
      {shown ? <div className="mt-2 space-y-2">{children}</div> : null}
    </div>
  );
}

export function Hatch({ className = "" }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={`inline-block h-3 w-3 border border-ink/60 ${className}`}
      style={{ backgroundImage: "repeating-linear-gradient(45deg, currentColor 0 2px, transparent 2px 5px)" }}
    />
  );
}
