import { Button } from "@/components/ui/button";

export function Composer({
  draft,
  sending,
  onDraft,
  onSend,
  label = "Message the Personal Assistant Agent",
  placeholder = "Ask about quotes, invoices, or today's work",
  fieldId = "assistant-draft",
}: {
  draft: string;
  sending: boolean;
  onDraft: (value: string) => void;
  onSend: () => void;
  label?: string;
  placeholder?: string;
  fieldId?: string;
}) {
  return (
    <form
      className="glass-tile flex items-center gap-2 rounded-full py-1.5 pl-4 pr-2 focus-within:ring-1 focus-within:ring-ink/25"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      <label className="sr-only" htmlFor={fieldId}>
        {label}
      </label>
      <input
        id={fieldId}
        className="min-h-11 min-w-0 flex-1 bg-transparent py-2 text-sm text-ink outline-none focus-visible:outline-none"
        value={draft}
        placeholder={placeholder}
        disabled={sending}
        onChange={(event) => onDraft(event.target.value)}
      />
      <Button type="submit" disabled={sending || draft.trim() === ""}>
        {sending ? "Sending" : "Send"}
      </Button>
    </form>
  );
}
