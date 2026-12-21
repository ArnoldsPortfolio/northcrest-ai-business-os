import { UserAvatar } from "@/components/user-avatar/UserAvatar";
import type { TeamMessage } from "./types";

export function ThreadTranscript({ messages }: { messages: TeamMessage[] }) {
  if (messages.length === 0) {
    return <p className="text-sm text-muted">No messages yet. Mention a teammate with @.</p>;
  }
  return (
    <ol className="space-y-2" data-team-thread>
      {messages.map((message) => (
        <li key={message.id} className="rounded-2xl bg-ink/[0.06] px-3 py-2 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="grid h-7 w-7 shrink-0 place-items-center overflow-hidden rounded-full border border-ink/15 text-[10px] font-semibold">
              <UserAvatar name={message.author_name} avatarUrl={message.avatar_url} />
            </span>
            <span className="font-medium">{message.author_name}</span>
            {message.source === "sms" ? (
              <span className="rounded-full border border-ink/15 px-2 py-0.5 text-[10px] text-muted">via SMS</span>
            ) : null}
          </div>
          <p className="mt-1 whitespace-pre-wrap">{message.body}</p>
        </li>
      ))}
    </ol>
  );
}
