import { RotateCcw } from "lucide-react";
import { friendlyError } from "./friendly-error";

/** A calm, actionable failure line. The message you typed and any text already received stay on screen. */
export function ErrorMessage({ raw, onRetry, busy }: { raw: string; onRetry?: () => void; busy?: boolean }) {
  return (
    <div role="alert" className="chat-enter flex flex-wrap items-center gap-2 text-sm text-muted">
      <span>{friendlyError(raw)}</span>
      {onRetry ? (
        <button
          type="button"
          disabled={busy}
          onClick={onRetry}
          className="inline-flex h-8 items-center gap-1.5 rounded-full border border-ink/20 px-3 text-xs text-ink transition-colors hover:bg-ink/10 disabled:opacity-40 motion-reduce:transition-none"
        >
          <RotateCcw size={13} aria-hidden /> Try again
        </button>
      ) : null}
    </div>
  );
}
