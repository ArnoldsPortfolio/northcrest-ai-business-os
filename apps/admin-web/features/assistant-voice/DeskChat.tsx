"use client";

import { Button } from "@/components/ui/button";
import { canUseAssistant } from "@/features/assistant/access";
import { useAssistantRuntime } from "@/features/assistant/runtime";
import { useSession } from "@/features/shell/session-context";
import { Mic, Send } from "lucide-react";
import { useEffect, useState } from "react";
import { QUICK_CHIPS, decideCard, nextReveal } from "./desk-chat";

export function DeskChat({ onMic }: { onMic: () => void }) {
  const { session } = useSession();
  const { thread } = useAssistantRuntime();
  const [shown, setShown] = useState("");
  const [cards, setCards] = useState(thread.suggestions);
  const messages = thread.detail?.messages.filter((message) => message.role !== "tool") ?? [];
  const last = [...messages].reverse().find((message) => message.role === "assistant");

  useEffect(() => {
    setCards(thread.suggestions);
  }, [thread.suggestions]);

  useEffect(() => {
    const full = last?.body ?? "";
    setShown("");
    if (!full) return;
    let current = "";
    const timer = window.setInterval(() => {
      current = nextReveal(current, full);
      setShown(current);
      if (current === full) window.clearInterval(timer);
    }, 30);
    return () => window.clearInterval(timer);
  }, [last?.body]);

  if (!canUseAssistant(session.role)) return null;

  return (
    <div className="flex min-h-[420px] flex-col gap-3">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Assistant</h2>
        <Button type="button" variant="outline" onClick={onMic} aria-label="Switch to voice">
          <Mic className="h-4 w-4" />
        </Button>
      </div>
      <ul className="flex flex-1 flex-col gap-2 overflow-y-auto" aria-live="polite">
        {messages.map((message) => (
          <li
            key={message.id}
            className={
              message.role === "owner"
                ? "self-end rounded-2xl bg-ink px-3 py-2 text-sm text-paper"
                : "self-start rounded-2xl bg-muted/30 px-3 py-2 text-sm"
            }
          >
            {message.id === last?.id ? shown || "…" : message.body}
          </li>
        ))}
        {thread.sending ? <li className="text-sm text-muted">Assistant is typing</li> : null}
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
            className="rounded-full border border-line px-3 py-1 text-xs"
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
          className="min-w-0 flex-1 rounded-xl border border-line px-3 py-2 text-sm"
          placeholder="Message your assistant"
        />
        <Button type="submit" aria-label="Send">
          <Send className="h-4 w-4" />
        </Button>
      </form>
    </div>
  );
}
