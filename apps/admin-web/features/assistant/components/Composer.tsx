import { Button } from "@/components/ui/button";

export function Composer({
  draft,
  sending,
  onDraft,
  onSend,
}: {
  draft: string;
  sending: boolean;
  onDraft: (value: string) => void;
  onSend: () => void;
}) {
  return (
    <form
      className="flex gap-2 border-t border-line pt-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      <label className="sr-only" htmlFor="assistant-draft">
        Message the Personal Assistant Agent
      </label>
      <input
        id="assistant-draft"
        className="min-w-0 flex-1 rounded-2xl border border-line bg-paper px-3 py-2 text-sm text-ink"
        value={draft}
        placeholder="Ask about quotes, invoices, or today's work"
        disabled={sending}
        onChange={(event) => onDraft(event.target.value)}
      />
      <Button type="submit" disabled={sending || draft.trim() === ""}>
        {sending ? "Sending" : "Send"}
      </Button>
    </form>
  );
}
