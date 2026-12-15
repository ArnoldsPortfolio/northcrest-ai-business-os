import { cn } from "@/lib/utils";
import type { AssistantMessage } from "../types";

export function MessageBubble({ message }: { message: AssistantMessage }) {
  const mine = message.role === "owner";
  return (
    <div className={cn("flex", mine ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "glass-tile max-w-[85%] rounded-3xl px-3 py-2 text-sm text-ink",
          mine ? "bg-ink/20" : "bg-ink/10",
        )}
      >
        <p className="whitespace-pre-wrap">{message.body}</p>
      </div>
    </div>
  );
}
