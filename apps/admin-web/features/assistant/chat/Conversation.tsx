"use client";

import type { AssistantMessage } from "../types";
import { visibleMessages } from "../view-models";
import { AgentActivity } from "./AgentActivity";
import { ErrorMessage } from "./ErrorMessage";
import { MessageItem } from "./MessageItem";
import { ToolChips } from "./ToolChips";
import { type ActivityStep, turnSteps } from "./activity";

type Props = {
  messages: AssistantMessage[];
  marks: Record<string, "stopped" | "interrupted">;
  sending: boolean;
  waitingApproval: boolean;
  error: string;
  onAskAgain: () => void;
  onRetry: () => void;
  tools: ActivityStep[];
  toolsFor: Record<string, ActivityStep[]>;
  onEdit: (messageId: string, text: string) => void;
};

/** The whole exchange: your lines, the agent's answers, and a thinking word while the next answer is being made. */
export function Conversation({ messages, marks, sending, waitingApproval, error, onAskAgain, onRetry, tools, toolsFor, onEdit }: Props) {
  const shown = visibleMessages(messages);
  const lastAnswer = [...shown].reverse().find((message) => message.role === "assistant");
  // The reply is not shown word by word. A short thinking word stands in until the whole answer is ready, then it renders formatted.
  const steps = turnSteps({ tools, sending, hasText: false, waitingApproval: waitingApproval && !sending, failed: false });
  return (
    <section aria-label="Conversation" className="space-y-5">
      {shown.map((message) => (
        <MessageItem
          key={message.id}
          message={message}
          mark={marks[message.id]}
          isLastAnswer={message.id === lastAnswer?.id && !sending}
          busy={sending}
          onAskAgain={onAskAgain}
          onRetry={onRetry}
          tools={toolsFor[message.id]}
          onEdit={onEdit}
        />
      ))}
      {sending && tools.some((step) => step.state !== "active") ? (
        <ToolChips steps={tools.filter((step) => step.state !== "active")} />
      ) : null}
      <AgentActivity steps={steps} />
      {error && !sending && !marks[shown[shown.length - 1]?.id ?? ""] ? (
        <ErrorMessage raw={error} onRetry={onRetry} busy={sending} />
      ) : null}
    </section>
  );
}
