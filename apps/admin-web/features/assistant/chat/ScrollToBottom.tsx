import { ArrowDown } from "lucide-react";

export function ScrollToBottom({ show, onClick }: { show: boolean; onClick: () => void }) {
  if (!show) return null;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label="Jump to the latest message"
      className="chat-enter fixed bottom-28 left-1/2 z-30 flex -translate-x-1/2 items-center gap-1.5 rounded-full border border-ink/20 bg-[var(--card)] px-3.5 py-2 text-sm shadow-lg transition-transform hover:-translate-y-0.5 motion-reduce:transition-none"
    >
      <ArrowDown size={14} aria-hidden />
      Latest
    </button>
  );
}
