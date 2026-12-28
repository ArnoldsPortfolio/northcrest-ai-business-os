import { activeMention, insertMention, mentionChoices } from "./mentions";

export function MentionComposer({
  draft,
  people,
  onDraft,
  onSend,
  sending,
}: {
  draft: string;
  people: { handle: string; fullName: string }[];
  onDraft: (value: string) => void;
  onSend: () => void;
  sending?: boolean;
}) {
  const query = activeMention(draft);
  const choices = query === null ? [] : mentionChoices(query, people);
  return (
    <form
      className="space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      <label className="block text-sm">
        Message
        <textarea
          aria-label="Message"
          value={draft}
          rows={3}
          onChange={(event) => onDraft(event.target.value)}
          placeholder="Ask @field or @riley.brooks"
          className="mt-1 w-full rounded-2xl border border-line bg-transparent px-3 py-2"
        />
      </label>
      {choices.length > 0 ? (
        <ul aria-label="Mention a teammate" className="flex flex-wrap gap-1.5">
          {choices.map((choice) => (
            <li key={choice.token}>
              <button
                type="button"
                className="rounded-full border border-line px-2 py-0.5 text-xs"
                onClick={() => onDraft(insertMention(draft, choice.token))}
              >
                @{choice.token}
                <span className="text-muted"> {choice.label}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <button type="submit" disabled={sending} className="rounded-full bg-accent-strong px-4 py-2 text-sm text-white">
        Send
      </button>
    </form>
  );
}
