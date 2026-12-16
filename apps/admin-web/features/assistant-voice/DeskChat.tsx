"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbStateFrom } from "@/components/agent-orb/orb";
import { Button } from "@/components/ui/button";
import { MessageBody } from "@/features/assistant/components/MessageBubble";
import { canUseAssistant } from "@/features/assistant/access";
import { useAssistantRuntime } from "@/features/assistant/runtime";
import { useSession } from "@/features/shell/session-context";
import { Mic, Send } from "lucide-react";
import { useEffect, useState } from "react";
import { QUICK_CHIPS, decideCard } from "./desk-chat";

export function DeskChat({ onMic }: { onMic: () => void }) {
  const { session } = useSession();
  const { thread, phase, speaker } = useAssistantRuntime();
  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const [cards, setCards] = useState(thread.suggestions);
  const messages = thread.detail?.messages.filter((message) => message.role !== "tool") ?? [];
  useEffect(() => {
    setCards(thread.suggestions);
  }, [thread.suggestions]);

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
      <ul className="flex flex-col gap-2">
        {cards.map((card) => (
          <li key={card.id} className="rounded-xl border border-line p-3 text-sm">
            <p className="font-medium">{card.title}</p>
            <p className="text-muted">{card.prompt}</p>
            <div className="mt-2 flex gap-2">
              <Button type="button" onClick={() => setCards((current) => decideCard(current, card.id, "applied"))}>
                Apply
              </Button>
              <Button type="button" variant="outline" onClick={() => setCards((current) => decideCard(current, card.id, "dismissed"))}>
                Dismiss
              </Button>
            </div>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        {QUICK_CHIPS.map((chip) => (
          <button
            key={chip}
            type="button"
            className="rounded-full border border-ink/15 bg-ink/10 px-3 py-1 text-xs text-ink"
            onClick={() => thread.setDraft(chip)}
          >
            {chip}
          </button>
        ))}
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
        <Button type="submit" aria-label="Send">
          <Send className="h-4 w-4" />
        </Button>
      </form>
    </div>
  );
}
