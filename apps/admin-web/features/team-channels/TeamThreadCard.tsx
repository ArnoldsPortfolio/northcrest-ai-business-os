import { MentionComposer } from "./MentionComposer";
import { ThreadTranscript } from "./ThreadTranscript";
import type { TeamMessage } from "./types";

export function TeamThreadCard({
  title,
  hint,
  messages,
  draft,
  people,
  notice,
  onDraft,
  onSend,
}: {
  title: string;
  hint: string;
  messages: TeamMessage[];
  draft: string;
  people: { handle: string; fullName: string }[];
  notice: string;
  onDraft: (value: string) => void;
  onSend: () => void;
}) {
  return (
    <section data-team-thread-panel className="glass-tile space-y-3 rounded-3xl p-4">
      <header>
        <h2 className="text-sm font-semibold">{title}</h2>
        <p className="mt-1 text-xs text-muted">{hint}</p>
      </header>
      <ThreadTranscript messages={messages} />
      <MentionComposer draft={draft} people={people} onDraft={onDraft} onSend={onSend} />
      {notice ? <p className="text-xs text-muted">{notice}</p> : null}
    </section>
  );
}
