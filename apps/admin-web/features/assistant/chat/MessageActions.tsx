"use client";

import { Check, Copy, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";

const BUTTON =
  "inline-flex h-8 items-center gap-1.5 rounded-full px-2.5 text-xs text-muted transition-colors hover:bg-ink/10 hover:text-ink focus-visible:bg-ink/10 motion-reduce:transition-none";

/** Quiet actions under an answer. Hidden until hover on desktop, always there on touch screens. */
export function MessageActions({ body, onAskAgain, always }: { body: string; onAskAgain?: () => void; always: boolean }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1800);
    return () => clearTimeout(timer);
  }, [copied]);
  return (
    <div
      className={`mt-1 flex items-center gap-1 transition-opacity motion-reduce:transition-none ${
        always ? "" : "md:opacity-0 md:group-focus-within:opacity-100 md:group-hover:opacity-100"
      }`}
    >
      <button
        type="button"
        className={BUTTON}
        title="Copy"
        onClick={() => {
          void navigator.clipboard?.writeText(body).then(() => setCopied(true));
        }}
      >
        {copied ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
        <output>{copied ? "Copied" : "Copy"}</output>
      </button>
      {onAskAgain ? (
        <button type="button" className={BUTTON} title="Ask again" onClick={onAskAgain}>
          <RotateCcw size={14} aria-hidden />
          Ask again
        </button>
      ) : null}
    </div>
  );
}
