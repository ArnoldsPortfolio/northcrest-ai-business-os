import { cn } from "@/lib/utils";
import type { AssistantMessage } from "../types";

export function MessageBubble({ message }: { message: AssistantMessage }) {
  const mine = message.role === "owner";
  return (
    <div className={cn("flex", mine ? "justify-end" : "justify-start")}>
      <div className={cn("max-w-[85%] rounded-2xl border border-line px-3 py-2 text-sm", mine ? "bg-ink text-paper" : "bg-paper text-ink")}>
        <p className="whitespace-pre-wrap">{message.body}</p>
      </div>
    </div>
  );
}
