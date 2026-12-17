"use client";

import { orbStateFrom } from "@/components/agent-orb/orb";
import { SendConfirm } from "@/features/agents-hub/SendConfirm";
import { agentChips } from "@/features/agents-hub/chips";
import { draftFromReply } from "@/features/agents-hub/drafts";
import { canUseAssistant } from "@/features/assistant/access";
import { ActionCards } from "@/features/assistant/components/ActionCards";
import { HistoryButton, HistoryPanel, RecentChats } from "@/features/assistant/components/ChatHistoryPanel";
import { MessageBubble } from "@/features/assistant/components/MessageBubble";
import { MessageList } from "@/features/assistant/components/MessageList";
import { SuggestionTiles, keepTiles, tilesFromSuggestions } from "@/features/assistant/components/SuggestionTiles";
import { useAssistantRuntime } from "@/features/assistant/runtime";
import { visibleMessages } from "@/features/assistant/view-models";
import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AskBar } from "./AskBar";
import { HomeHeader } from "./HomeHeader";
import { HomeHero } from "./HomeHero";
import { canReadLeads, canSeeMoney } from "./access";
import { quickTarget, showAssistantThread } from "./actions";
import { greetingLine } from "./greeting";

export function HomeScreen() {
  const { session } = useSession();
  const router = useRouter();
  const ports = usePorts();
  const runtime = useAssistantRuntime();
  const money = canSeeMoney(session.role);
  const glance = useResource(() => ports.glance.load({ money, leads: canReadLeads(session.role) }), `home-glance-${session.role}`, 15_000);
  const { thread, phase, speaker } = runtime;
  const messages = visibleMessages(thread.detail?.messages ?? []);
  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [pending, setPending] = useState("");
  const [sendDraft, setSendDraft] = useState<{ channel: string; body: string } | null>(null);
  const ownerBodies = messages.filter((message) => message.role === "owner").map((message) => message.body);
  const opened = showAssistantThread(messages.length, pending.length > 0, thread.sending);

  function ask(text: string) {
    const cleaned = text.trim();
    if (!cleaned) return;
    setPending(cleaned);
    void thread.sendText(cleaned);
  }

  useEffect(() => {
    if (thread.error) setPending("");
    if (!thread.sending && messages.some((message) => message.role === "owner" && message.body === pending)) setPending("");
  }, [messages, pending, thread.error, thread.sending]);

  function onQuick(id: Parameters<typeof quickTarget>[0]) {
    const target = quickTarget(id, money);
    if ("href" in target) {
      router.push(target.href);
      return;
    }
    ask(target.send);
  }

  if (!canUseAssistant(session.role)) {
    return (
      <div className="mx-auto flex w-full max-w-lg flex-col gap-6 md:max-w-xl lg:max-w-4xl 2xl:max-w-5xl">
        <HomeHeader state="idle" status="Not available" />
        <p className="text-sm text-muted">The Personal Assistant Agent is not available for this role.</p>
        <Link href="/dashboard" className="text-sm underline">
          Command Center
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-1.5rem)] w-full max-w-lg flex-col md:max-w-xl lg:max-w-4xl 2xl:max-w-5xl">
      <HomeHeader
        state={orbState}
        status="On the desk"
        extra={<HistoryButton open={historyOpen} onToggle={() => setHistoryOpen((open) => !open)} />}
      />
      {historyOpen ? null : (
        <RecentChats
          threads={thread.threads}
          activeId={thread.detail?.thread.id ?? null}
          busy={thread.sending}
          onNew={thread.startNew}
          onOpen={thread.openThread}
        />
      )}
      {historyOpen ? (
        <HistoryPanel
          threads={thread.threads}
          activeId={thread.detail?.thread.id ?? null}
          busy={thread.sending}
          onNew={thread.startNew}
          onOpen={thread.openThread}
          onRename={thread.renameThread}
          onDelete={thread.deleteThread}
          onClose={() => setHistoryOpen(false)}
        />
      ) : null}
      <div className="mt-4 flex-1">
        {thread.loading && !opened ? <p className="text-sm text-muted">Opening this chat.</p> : null}
        {opened ? (
          <div className="space-y-3">
            {messages.length > 0 ? <MessageList messages={thread.detail?.messages ?? []} /> : null}
            {pending && !messages.some((message) => message.role === "owner" && message.body === pending) ? (
              <MessageBubble message={{ id: "pending-owner", role: "owner", modality: "text", body: pending, model: null }} />
            ) : null}
            {thread.sending ? <p className="text-sm text-muted">{thread.live || "Typing"}</p> : null}
            <ActionCards
              actions={thread.actions}
              busy={thread.acting || thread.sending}
              onConfirm={(id) => void thread.confirmAction(id)}
              onCancel={(id) => void thread.cancelAction(id)}
              onConfirmAll={() => void thread.confirmAll()}
            />
            {!thread.sending && messages.length > 0 && !thread.actions.some((item) => item.status === "proposed") ? (
              <SuggestionTiles
                tiles={keepTiles(tilesFromSuggestions(thread.suggestions, 3, ownerBodies), agentChips("personal-assistant"), ownerBodies)}
                disabled={thread.sending}
                onChoose={ask}
              />
            ) : null}
            {(thread.detail?.messages ?? []).map((message) => {
              const draft = message.role === "assistant" ? draftFromReply(message.body) : null;
              if (!draft) return null;
              return (
                <button
                  key={`${message.id}-send`}
                  type="button"
                  className="rounded-full border border-ink/15 px-3 py-1 text-sm"
                  onClick={() => setSendDraft(draft)}
                >
                  Review & send
                </button>
              );
            })}
          </div>
        ) : null}
        {!thread.loading && !opened ? (
          <HomeHero
            hello={greetingLine(session.userName, new Date())}
            glance={glance.status === "ready" ? glance.data : null}
            loading={glance.status === "loading"}
            showOwed={money}
            onQuick={onQuick}
          />
        ) : null}
      </div>
      {thread.error ? <p className="mt-2 text-xs text-muted">{thread.error}</p> : null}
      {sendDraft ? (
        <div className="mt-3">
          <SendConfirm key={`${sendDraft.channel}-${sendDraft.body}`} initial={sendDraft} onClose={() => setSendDraft(null)} />
        </div>
      ) : null}
      <AskBar
        draft={thread.draft}
        sending={thread.sending}
        phase={phase}
        onDraft={thread.setDraft}
        onSend={() => ask(thread.draft)}
        onListen={runtime.toggleListen}
      />
    </div>
  );
}
