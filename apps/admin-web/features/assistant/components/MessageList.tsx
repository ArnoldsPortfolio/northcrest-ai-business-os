import { EmptyState } from "@/components/states";
import type { AssistantMessage } from "../types";
import { visibleMessages } from "../view-models";
import { MessageBubble } from "./MessageBubble";

export function MessageList({ messages }: { messages: AssistantMessage[] }) {
  const shown = visibleMessages(messages);
  if (shown.length === 0) {
    return (
      <EmptyState
        title="Ask me anything about your business"
        hint="The Personal Assistant Agent reads your company's agents and suggests next steps."
      />
    );
  }
  return (
    <div aria-live="polite" className="space-y-3">
      {shown.map((message) => (
        <MessageBubble key={message.id} message={message} />
      ))}
    </div>
  );
}
