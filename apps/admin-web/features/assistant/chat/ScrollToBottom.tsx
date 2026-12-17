import { ArrowDown } from "lucide-react";

/** `where` positions it. The page default is fixed to the screen; inside a panel pass an absolute spot. */
export function ScrollToBottom({ show, onClick, where = "fixed bottom-28" }: { show: boolean; onClick: () => void; where?: string }) {
  if (!show) return null;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label="Jump to the latest message"
      className={`chat-enter ${where} left-1/2 z-30 flex -translate-x-1/2 items-center gap-1.5 rounded-full border border-ink/20 bg-[var(--card)] px-3.5 py-2 text-sm shadow-lg transition-transform hover:-translate-y-0.5 motion-reduce:transition-none`}
    >
      <ArrowDown size={14} aria-hidden />
      Latest
    </button>
  );
}
