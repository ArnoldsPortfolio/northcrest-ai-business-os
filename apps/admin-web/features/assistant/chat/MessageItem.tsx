"use client";

import { RotateCcw } from "lucide-react";
import { memo } from "react";
import { ConfirmChoices } from "../components/ConfirmChoices";
import { MessageBubble } from "../components/MessageBubble";
import type { AssistantMessage } from "../types";
import { AgentActivity } from "./AgentActivity";
import { MessageActions } from "./MessageActions";
import { MessageEdit } from "./MessageEdit";
import { type ActivityStep, finishedSteps } from "./activity";
import { asksConfirm } from "./confirm-ask";

type Props = {
  message: AssistantMessage;
  mark?: "stopped" | "interrupted";
  isLastAnswer: boolean;
  busy: boolean;
  onAskAgain: () => void;
  onRetry: () => void;
  tools?: ActivityStep[];
  onEdit: (messageId: string, text: string) => void;
  onConfirmYes?: () => void;
  onConfirmNo?: () => void;
  onConfirmOther?: () => void;
};

/** One line of the chat. Answers get quiet actions; an unfinished answer says so and offers a retry. */
export const MessageItem = memo(function MessageItem({
  message,
  mark,
  isLastAnswer,
  busy,
  onAskAgain,
  onRetry,
  tools,
  onEdit,
  onConfirmYes,
  onConfirmNo,
  onConfirmOther,
}: Props) {
  const answer = message.role === "assistant";
  // Lines still waiting for their server id cannot be edited yet.
  const editable = message.role === "owner" && !message.id.startsWith("local-") && !message.attachments?.length;
  const showConfirm = Boolean(
    answer && isLastAnswer && !busy && !mark && asksConfirm(message.body) && onConfirmYes && onConfirmNo && onConfirmOther,
  );
  return (
    <div className="group">
      <div className={answer ? "flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between" : undefined}>
        <div className="min-w-0 flex-1">
          <MessageBubble message={message} />
        </div>
        {answer ? (
          <aside className="order-first w-full shrink-0 sm:order-none sm:w-44 sm:pt-1" aria-label="Agent reasoning">
            <AgentActivity steps={finishedSteps(tools ?? [])} persist />
          </aside>
        ) : null}
      </div>
      {editable ? <MessageEdit body={message.body} busy={busy} onSave={(text) => onEdit(message.id, text)} /> : null}
      {showConfirm && onConfirmYes && onConfirmNo && onConfirmOther ? (
        <ConfirmChoices disabled={busy} onYes={onConfirmYes} onNo={onConfirmNo} onOther={onConfirmOther} />
      ) : null}
      {answer && mark ? (
        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
          {mark === "stopped" ? "You stopped this reply." : "Something interrupted the response."}
          <button
            type="button"
            disabled={busy}
            onClick={onRetry}
            className="inline-flex h-8 items-center gap-1.5 rounded-full border border-ink/20 px-3 text-xs text-ink transition-colors hover:bg-ink/10 disabled:opacity-40 motion-reduce:transition-none"
          >
            <RotateCcw size={13} aria-hidden /> Try again
          </button>
        </p>
      ) : null}
      {answer && !mark ? (
        <MessageActions body={message.body} always={isLastAnswer} onAskAgain={isLastAnswer && !busy ? onAskAgain : undefined} />
      ) : null}
    </div>
  );
});
