"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbStateFrom } from "@/components/agent-orb/orb";
import { agentChips } from "@/features/agents-hub/chips";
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
import { useRef, useState } from "react";

/** The side-panel chat. Same conversation, composer and scrolling as the main chat, in a column. */
export function DeskChat({ onMic: _onMic }: { onMic: () => void }) {
  const { session } = useSession();
  const runtime = useAssistantRuntime();
  const { thread, phase, speaker } = runtime;
  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const messages = visibleMessages(thread.detail?.messages ?? []);
  const asked = messages.filter((message) => message.role === "owner").map((message) => message.body);
  const scroller = useRef<HTMLDivElement>(null);
  const [otherCue, setOtherCue] = useState(0);
  const follow = useFollowScroll(`${messages.length}-${thread.live.length}-${thread.sending}-${thread.actions.length}`, scroller);
  const waitingApproval = thread.actions.some((item) => item.status === "proposed");

  if (!canUseAssistant(session.role)) return null;

  function ask(text: string) {
    const cleaned = text.trim();
    if (!cleaned && thread.files.length === 0) return;
    follow.followNow();
    void thread.sendText(cleaned);
  }

  return (
    <div className="relative flex min-h-0 flex-1 flex-col gap-3">
      <div className="flex justify-center">
        <AgentOrb agent="assistant" state={orbState} size={56} />
        <h2 className="sr-only">Personal Assistant Agent</h2>
      </div>
      <div ref={scroller} className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
        {!thread.loading || messages.length > 0 ? <WhatCanYouDo disabled={thread.sending} onAsk={ask} /> : null}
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
          narrow
          actions={thread.actions}
          busy={thread.acting || thread.sending}
          onConfirm={(id) => void thread.confirmAction(id)}
          onCancel={(id) => void thread.cancelAction(id)}
          onConfirmAll={() => void thread.confirmAll()}
        />
        {!thread.sending && messages.length > 0 && !waitingApproval ? (
          <SuggestionTiles
            tiles={keepTiles(
              tilesFromSuggestions(thread.suggestions, 4, asked),
              agentChips("personal-assistant"),
              asked,
              4,
              asked.at(-1) ?? "",
            )}
            disabled={thread.sending}
            onChoose={ask}
          />
        ) : null}
      </div>
      <ScrollToBottom show={messages.length > 0 && !follow.atBottom} onClick={follow.jumpToBottom} where="absolute bottom-24" />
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
        callStatus={runtime.callStatus}
        voiceNote={runtime.voiceNote}
        readBars={runtime.readBars}
        reducedMotion={runtime.reducedMotion}
        fieldId="panel-ask"
        placeholder={otherCue > 0 ? "Type what you want instead…" : undefined}
        focusNonce={otherCue}
      />
    </div>
  );
}
