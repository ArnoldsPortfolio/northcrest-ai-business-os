/** Three quiet dots and a short label. It never spins. Motion stops under reduced motion. */
export function ThinkingIndicator({ label = "Thinking" }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-muted">
      <span aria-hidden className="inline-flex items-center gap-1">
        <span className="chat-dot h-1.5 w-1.5 rounded-full bg-current" />
        <span className="chat-dot h-1.5 w-1.5 rounded-full bg-current [animation-delay:150ms]" />
        <span className="chat-dot h-1.5 w-1.5 rounded-full bg-current [animation-delay:300ms]" />
      </span>
      {label}…
    </span>
  );
}
