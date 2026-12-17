"use client";

import type { AssistantMessage } from "../types";
import { visibleMessages } from "../view-models";
import { AgentActivity } from "./AgentActivity";
import { ErrorMessage } from "./ErrorMessage";
import { MessageItem } from "./MessageItem";
import { ToolChips } from "./ToolChips";
import { type ActivityStep, turnSteps } from "./activity";
import { RichText } from "./rich-text";

type Props = {
  messages: AssistantMessage[];
  marks: Record<string, "stopped" | "interrupted">;
  live: string;
  sending: boolean;
  waitingApproval: boolean;
  error: string;
  onAskAgain: () => void;
  onRetry: () => void;
  tools: ActivityStep[];
  toolsFor: Record<string, ActivityStep[]>;
  onEdit: (messageId: string, text: string) => void;
};

/** The whole exchange: your lines, the agent's answers, the reply as it streams in, and what the agent is doing. */
export function Conversation({ messages, marks, live, sending, waitingApproval, error, onAskAgain, onRetry, tools, toolsFor, onEdit }: Props) {
  const shown = visibleMessages(messages);
  const lastAnswer = [...shown].reverse().find((message) => message.role === "assistant");
  const streaming = sending && live.length > 0;
  // While words are arriving, the words are the feedback. The activity line is only for thinking and for approval.
  const steps = streaming ? [] : turnSteps({ tools, sending, hasText: false, waitingApproval: waitingApproval && !sending, failed: false });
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
      {streaming ? (
        <div className="max-w-[46rem] text-base text-ink">
          <ToolChips steps={tools.filter((step) => step.state !== "active")} />
          <RichText text={live} />
        </div>
      ) : null}
      <AgentActivity steps={steps} />
      {error && !sending && !marks[shown[shown.length - 1]?.id ?? ""] ? (
        <ErrorMessage raw={error} onRetry={onRetry} busy={sending} />
      ) : null}
    </section>
  );
}
