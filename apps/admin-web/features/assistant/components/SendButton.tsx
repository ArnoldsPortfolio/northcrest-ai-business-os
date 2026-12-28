import { Send } from "lucide-react";

/** Sends the message in the box next to it. Put it inside the chat form. */
export function SendButton({ disabled }: { disabled: boolean }) {
  return (
    <button
      type="submit"
      disabled={disabled}
      aria-label="Send"
      title="Send"
      className="flex h-11 shrink-0 items-center gap-2 rounded-full bg-accent-strong px-4 text-sm font-medium text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-100"
    >
      Send
      <Send size={16} aria-hidden />
    </button>
  );
}
