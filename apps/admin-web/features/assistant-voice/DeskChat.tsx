"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbStateFrom } from "@/components/agent-orb/orb";
import { Button } from "@/components/ui/button";
import { agentChips } from "@/features/agents-hub/chips";
import { canUseAssistant } from "@/features/assistant/access";
import { ThinkingIndicator } from "@/features/assistant/chat/ThinkingIndicator";
import { RichText } from "@/features/assistant/chat/rich-text";
import { ActionCards } from "@/features/assistant/components/ActionCards";
import { MessageBody } from "@/features/assistant/components/MessageBubble";
import { SuggestionTiles, keepTiles, tilesFromSuggestions } from "@/features/assistant/components/SuggestionTiles";
import { useAssistantRuntime } from "@/features/assistant/runtime";
import { useSession } from "@/features/shell/session-context";
import { Mic, Send, Square } from "lucide-react";
import { useEffect, useRef } from "react";

export function DeskChat({ onMic }: { onMic: () => void }) {
  const { session } = useSession();
  const { thread, phase, speaker } = useAssistantRuntime();
  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const messages = thread.detail?.messages.filter((message) => message.role !== "tool") ?? [];
  const asked = messages.filter((message) => message.role === "owner").map((message) => message.body);

  const last = messages[messages.length - 1];
  const answered = !thread.sending && last?.role === "assistant";
  const scroller = useRef<HTMLDivElement>(null);
  const tail = `${messages.length}-${thread.sending}-${thread.actions.length}-${thread.suggestions.length}`;
  // biome-ignore lint/correctness/useExhaustiveDependencies: scroll whenever the content grows
  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight });
  }, [tail]);

  if (!canUseAssistant(session.role)) return null;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <AgentOrb agent="assistant" state={orbState} size={40} />
          <h2 className="sr-only">Assistant</h2>
        </div>
        <Button type="button" variant="outline" onClick={onMic} aria-label="Switch to voice">
          {phase === "listening" ? <AgentOrb agent="assistant" state="listening" size={24} decorative /> : <Mic className="h-4 w-4" />}
        </Button>
      </div>
      <div ref={scroller} className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto">
        <ul className="flex flex-col gap-2" aria-live="polite">
          {messages.map((message) => (
            <li
              key={message.id}
              className={
                message.role === "owner"
                  ? "glass-tile self-end rounded-3xl bg-ink/20 px-3 py-2 text-sm text-ink"
                  : "glass-tile self-start rounded-3xl px-3 py-2 text-sm text-ink"
              }
            >
              <MessageBody body={message.body} />
            </li>
          ))}
          {thread.sending ? (
            <li className="self-start px-1 text-sm">{thread.live ? <RichText text={thread.live} /> : <ThinkingIndicator />}</li>
          ) : null}
        </ul>
        {answered ? (
          <>
            <ActionCards
              narrow
              actions={thread.actions}
              busy={thread.acting || thread.sending}
              onConfirm={(id) => void thread.confirmAction(id)}
              onCancel={(id) => void thread.cancelAction(id)}
              onConfirmAll={() => void thread.confirmAll()}
            />
            {!thread.actions.some((item) => item.status === "proposed") ? (
              <SuggestionTiles
                tiles={keepTiles(tilesFromSuggestions(thread.suggestions, 4, asked), agentChips("personal-assistant"), asked)}
                disabled={thread.sending}
                narrow
                onChoose={(text) => void thread.sendText(text)}
              />
            ) : null}
          </>
        ) : null}
      </div>
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          void thread.send();
        }}
      >
        <input
          aria-label="Message"
          value={thread.draft}
          onChange={(event) => thread.setDraft(event.target.value)}
          className="glass-tile min-w-0 flex-1 rounded-full bg-transparent px-4 py-2 text-sm text-ink outline-none focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ink/25"
          placeholder="Message your assistant"
        />
        {thread.sending ? (
          <Button type="button" variant="outline" aria-label="Stop generating" onClick={thread.stop}>
            <Square className="h-3.5 w-3.5" fill="currentColor" />
          </Button>
        ) : (
          <Button type="submit" aria-label="Send">
            <Send className="h-4 w-4" />
          </Button>
        )}
      </form>
    </div>
  );
}
