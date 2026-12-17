"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbStateFrom } from "@/components/agent-orb/orb";
import { Button } from "@/components/ui/button";
import { agentChips } from "@/features/agents-hub/chips";
import { canUseAssistant } from "@/features/assistant/access";
import { ActionCards } from "@/features/assistant/components/ActionCards";
import { RecentChats } from "@/features/assistant/components/ChatHistoryPanel";
import { MessageBody } from "@/features/assistant/components/MessageBubble";
import { SuggestionTiles, keepTiles, tilesFromPrompts, tilesFromSuggestions } from "@/features/assistant/components/SuggestionTiles";
import { useAssistantRuntime } from "@/features/assistant/runtime";
import { useSession } from "@/features/shell/session-context";
import { Mic, Send } from "lucide-react";

export function DeskChat({ onMic }: { onMic: () => void }) {
  const { session } = useSession();
  const { thread, phase, speaker } = useAssistantRuntime();
  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const messages = thread.detail?.messages.filter((message) => message.role !== "tool") ?? [];
  const asked = messages.filter((message) => message.role === "owner").map((message) => message.body);

  if (!canUseAssistant(session.role)) return null;

  return (
    <div className="flex min-h-[420px] flex-col gap-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <AgentOrb agent="assistant" state={orbState} size={40} />
          <h2 className="text-lg font-semibold">Assistant</h2>
        </div>
        <Button type="button" variant="outline" onClick={onMic} aria-label="Switch to voice">
          {phase === "listening" ? <AgentOrb agent="assistant" state="listening" size={24} decorative /> : <Mic className="h-4 w-4" />}
        </Button>
      </div>
      <RecentChats
        threads={thread.threads}
        activeId={thread.detail?.thread.id ?? null}
        busy={thread.sending}
        onNew={thread.startNew}
        onOpen={thread.openThread}
      />
      <ul className="flex flex-1 flex-col gap-2 overflow-y-auto" aria-live="polite">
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
        {thread.sending ? <li className="text-sm text-muted">{thread.live || "Assistant is typing"}</li> : null}
      </ul>
      <ActionCards
        narrow
        actions={thread.actions}
        busy={thread.acting || thread.sending}
        onConfirm={(id) => void thread.confirmAction(id)}
        onCancel={(id) => void thread.cancelAction(id)}
        onConfirmAll={() => void thread.confirmAll()}
      />
      {!thread.sending && !thread.actions.some((item) => item.status === "proposed") ? (
        <SuggestionTiles
          tiles={
            messages.length === 0
              ? tilesFromPrompts(agentChips("personal-assistant"))
              : keepTiles(tilesFromSuggestions(thread.suggestions, 3, asked), agentChips("personal-assistant"), asked)
          }
          disabled={thread.sending}
          narrow
          onChoose={(text) => void thread.sendText(text)}
        />
      ) : null}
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
        <Button type="submit" aria-label="Send">
          <Send className="h-4 w-4" />
        </Button>
      </form>
    </div>
  );
}
