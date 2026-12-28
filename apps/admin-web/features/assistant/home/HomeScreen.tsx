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
import { useIdleReset } from "@/features/assistant/chat/idle-reset";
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
import { useRef, useState } from "react";
import { HomeCards } from "./HomeCards";
import { HomeHeader } from "./HomeHeader";
import { HomeHero } from "./HomeHero";
import { canReadHomeOverview, canReadLeads, canSeeMoney } from "./access";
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
  const [otherCue, setOtherCue] = useState(0);
  const ownerBodies = messages.filter((message) => message.role === "owner").map((message) => message.body);
  const opened = showAssistantThread(messages.length, false, thread.sending);
  const scroller = useRef<HTMLDivElement>(null);
  const follow = useFollowScroll(`${messages.length}-${thread.live.length}-${thread.sending}-${thread.actions.length}`, scroller);
  const waitingApproval = thread.actions.some((item) => item.status === "proposed");
  // Any touch, key or scroll in the chat counts as activity and restarts the idle clock.
  const [touches, setTouches] = useState(0);
  const touch = () => setTouches((count) => count + 1);
  useIdleReset(
    `${messages.length}-${thread.live.length}-${thread.sending}-${thread.actions.length}-${thread.draft.length}-${phase}-${touches}`,
    {
      hasMessages: messages.length > 0,
      sending: thread.sending,
      waitingApproval,
      draft: thread.draft,
      listening: phase === "listening",
      queued: thread.queue.length,
    },
    () => void thread.startNew(),
  );

  function ask(text: string) {
    const cleaned = text.trim();
    if (!cleaned && thread.files.length === 0) return;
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
    <div
      className="mx-auto flex h-[calc(100dvh-7rem)] w-full max-w-lg flex-col md:h-[calc(100dvh-1.5rem)] md:max-w-xl lg:max-w-4xl 2xl:max-w-5xl"
      onPointerDownCapture={touch}
      onKeyDownCapture={touch}
    >
      <HomeHeader state={orbState} status="On the desk" />
      <div className="relative mt-4 min-h-0 flex-1">
        <div
          ref={scroller}
          onScroll={touch}
          aria-label="Chat"
          className="chat-pane h-full overflow-y-auto overscroll-contain rounded-3xl p-3 sm:p-4"
        >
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
                onConfirmYes={() => ask("Yes")}
                onConfirmNo={() => ask("No")}
                onConfirmOther={() => setOtherCue((count) => count + 1)}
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
                  tiles={keepTiles(
                    tilesFromSuggestions(thread.suggestions, 4, ownerBodies),
                    agentChips("personal-assistant"),
                    ownerBodies,
                    4,
                    ownerBodies.at(-1) ?? "",
                  )}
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
              <HomeCards owner={money} enabled={canReadHomeOverview(session.role)} />
              <div className="mt-4">
                <GuidedTour />
              </div>
            </div>
          ) : null}
        </div>
        <ScrollToBottom show={opened && !follow.atBottom} onClick={follow.jumpToBottom} where="absolute bottom-3" />
      </div>
      {sendDraft ? (
        <div className="mt-3">
          <SendConfirm key={`${sendDraft.channel}-${sendDraft.body}`} initial={sendDraft} onClose={() => setSendDraft(null)} />
        </div>
      ) : null}
      <MessageComposer
        draft={thread.draft}
        sending={thread.sending}
        phase={phase}
        onDraft={thread.setDraft}
        files={thread.files}
        onAddFiles={thread.addFiles}
        onRemoveFile={thread.removeFile}
        onSend={() => ask(thread.draft)}
        onStop={thread.stop}
        queue={thread.queue}
        queuePaused={thread.queuePaused}
        onUnqueue={thread.unqueue}
        onResume={thread.resumeQueue}
        onListen={runtime.toggleListen}
        onDictate={runtime.toggleDictate}
        mode={runtime.mode}
        readBars={runtime.readBars}
        reducedMotion={runtime.reducedMotion}
        callStatus={runtime.callStatus}
        voiceNote={runtime.voiceNote}
        placeholder={otherCue > 0 ? "Type what you want instead…" : undefined}
        focusNonce={otherCue}
      />
    </div>
  );
}
