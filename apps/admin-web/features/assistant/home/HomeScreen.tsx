"use client";

import { orbStateFrom } from "@/components/agent-orb/orb";
import { SendConfirm } from "@/features/agents-hub/SendConfirm";
import { agentChips } from "@/features/agents-hub/chips";
import { draftFromReply } from "@/features/agents-hub/drafts";
import { canUseAssistant } from "@/features/assistant/access";
import { Conversation } from "@/features/assistant/chat/Conversation";
import { MessageComposer } from "@/features/assistant/chat/MessageComposer";
import { ScrollToBottom } from "@/features/assistant/chat/ScrollToBottom";
import { useFollowScroll } from "@/features/assistant/chat/follow-scroll";
import { ActionCards } from "@/features/assistant/components/ActionCards";
import { SuggestionTiles, keepTiles, tilesFromSuggestions } from "@/features/assistant/components/SuggestionTiles";
import { WhatCanYouDo } from "@/features/assistant/components/WhatCanYouDo";
import { useAssistantRuntime } from "@/features/assistant/runtime";
import { visibleMessages } from "@/features/assistant/view-models";
import { useSession } from "@/features/shell/session-context";
import { GuidedTour } from "@/features/tour/GuidedTour";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { HomeCards } from "./HomeCards";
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
  const [sendDraft, setSendDraft] = useState<{ channel: string; body: string } | null>(null);
  const ownerBodies = messages.filter((message) => message.role === "owner").map((message) => message.body);
  const opened = showAssistantThread(messages.length, false, thread.sending);
  const follow = useFollowScroll(`${messages.length}-${thread.live.length}-${thread.sending}-${thread.actions.length}`);
  const waitingApproval = thread.actions.some((item) => item.status === "proposed");

  function ask(text: string) {
    const cleaned = text.trim();
    if (!cleaned) return;
    follow.followNow();
    void thread.sendText(cleaned);
  }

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
      <HomeHeader state={orbState} status="On the desk" />
      <div className="mt-4 flex-1">
        {thread.loading && !opened ? <p className="text-sm text-muted">Opening this chat.</p> : null}
        {!thread.loading || opened ? (
          <div className="mb-4">
            <WhatCanYouDo disabled={thread.sending} onAsk={ask} />
          </div>
        ) : null}
        {opened ? (
          <div className="space-y-3">
            <Conversation
              messages={thread.detail?.messages ?? []}
              marks={thread.marks}
              sending={thread.sending}
              waitingApproval={waitingApproval}
              error={thread.error}
              onAskAgain={() => void thread.askAgain()}
              onRetry={() => void thread.retry()}
              tools={thread.tools}
              toolsFor={thread.toolsFor}
              onEdit={(id, text) => void thread.editMessage(id, text)}
            />
            <ActionCards
              actions={thread.actions}
              busy={thread.acting || thread.sending}
              onConfirm={(id) => void thread.confirmAction(id)}
              onCancel={(id) => void thread.cancelAction(id)}
              onConfirmAll={() => void thread.confirmAll()}
            />
            {!thread.sending && messages.length > 0 && !thread.actions.some((item) => item.status === "proposed") ? (
              <SuggestionTiles
                tiles={keepTiles(tilesFromSuggestions(thread.suggestions, 4, ownerBodies), agentChips("personal-assistant"), ownerBodies)}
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
        {!thread.loading && !opened ? (
          <div className="mt-4">
            <HomeCards owner={money} />
            <div className="mt-4">
              <GuidedTour />
            </div>
          </div>
        ) : null}
      </div>
      {sendDraft ? (
        <div className="mt-3">
          <SendConfirm key={`${sendDraft.channel}-${sendDraft.body}`} initial={sendDraft} onClose={() => setSendDraft(null)} />
        </div>
      ) : null}
      <ScrollToBottom show={opened && !follow.atBottom} onClick={follow.jumpToBottom} />
      <MessageComposer
        draft={thread.draft}
        sending={thread.sending}
        phase={phase}
        onDraft={thread.setDraft}
        onSend={() => ask(thread.draft)}
        onStop={thread.stop}
        queue={thread.queue}
        queuePaused={thread.queuePaused}
        onUnqueue={thread.unqueue}
        onResume={thread.resumeQueue}
        onListen={runtime.toggleListen}
        readBars={runtime.readBars}
        reducedMotion={runtime.reducedMotion}
      />
    </div>
  );
}
