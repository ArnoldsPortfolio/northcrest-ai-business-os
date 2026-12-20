"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbForAgentKey, orbStateFrom } from "@/components/agent-orb/orb";
import { canUseAssistant } from "@/features/assistant/access";
import { Conversation } from "@/features/assistant/chat/Conversation";
import { MessageComposer } from "@/features/assistant/chat/MessageComposer";
import { ScrollToBottom } from "@/features/assistant/chat/ScrollToBottom";
import { useFollowScroll } from "@/features/assistant/chat/follow-scroll";
import { ActionCards } from "@/features/assistant/components/ActionCards";
import { MessageBubble } from "@/features/assistant/components/MessageBubble";
import { SuggestionTiles, keepTiles, tilesFromPrompts, tilesFromSuggestions } from "@/features/assistant/components/SuggestionTiles";
import { WhatCanYouDo } from "@/features/assistant/components/WhatCanYouDo";
import { useAssistantThread } from "@/features/assistant/hooks/use-assistant-thread";
import { useReplySpeaker } from "@/features/assistant/hooks/use-reply-speaker";
import { ListenSession } from "@/features/assistant/listen/listen-session";
import { AnalyserMicMeter } from "@/features/assistant/listen/mic-meter";
import type { ListenPhase } from "@/features/assistant/listen/opening";
import { BrowserSpeechInput } from "@/features/assistant/listen/speech-input";
import type { AssistantMessage } from "@/features/assistant/types";
import { oneReply, visibleMessages } from "@/features/assistant/view-models";
import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { ChevronLeft, Settings } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ReceptionistSettings } from "./ReceptionistSettings";
import { SendConfirm } from "./SendConfirm";
import { hubAgent } from "./agents";
import { agentChips } from "./chips";
import { type OutboundDraft, draftFromReply } from "./drafts";
import { type DepartmentGate, canEnableDepartment, readDepartmentGate } from "./open-chat";
import type { Personality, TonePreset } from "./types";

const RECEPTIONIST = "cs-voice-receptionist";

function isDepartment(gate: DepartmentGate | "open" | "loading" | null): gate is DepartmentGate {
  return typeof gate === "object" && gate !== null;
}

export function AgentChat({ agentKey }: { agentKey: string }) {
  const { session } = useSession();
  const { assistant, voice, hub } = usePorts();
  const allowed = canUseAssistant(session.role);
  const known = hubAgent(agentKey);
  const orb = orbForAgentKey(agentKey) ?? "assistant";
  const receptionist = agentKey === RECEPTIONIST;
  const [label, setLabel] = useState(known?.title ?? "");
  const [gate, setGate] = useState<DepartmentGate | null | "open" | "loading">("loading");
  const [phase, setPhase] = useState<ListenPhase>("off");
  const [settings, setSettings] = useState(false);
  const [profile, setProfile] = useState<Personality | null>(null);
  const [toneError, setToneError] = useState("");
  const [tonePending, setTonePending] = useState(false);
  const [sendDraft, setSendDraft] = useState<OutboundDraft | null>(null);
  const [otherCue, setOtherCue] = useState(0);
  const [enabling, setEnabling] = useState(false);
  const speaker = useReplySpeaker(voice);
  const chatOpen = gate === "open" || (isDepartment(gate) && gate.enabled);
  const thread = useAssistantThread(assistant, chatOpen && allowed, speaker.playback, agentKey);
  const sendVoice = useRef(thread.sendVoice);
  sendVoice.current = thread.sendVoice;
  const listen = useRef<ListenSession | null>(null);
  if (listen.current === null) {
    listen.current = new ListenSession(new AnalyserMicMeter(), new BrowserSpeechInput(), (text) => void sendVoice.current(text), setPhase);
  }

  useEffect(() => {
    if (known?.title) {
      setLabel(known.title);
      return;
    }
    let cancelled = false;
    assistant
      .profile(agentKey)
      .then((next) => {
        if (!cancelled) setLabel(next.agent.name);
      })
      .catch(() => {
        if (!cancelled) setLabel("Desk agent");
      });
    return () => {
      cancelled = true;
    };
  }, [agentKey, assistant, known?.title]);

  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    setGate("loading");
    assistant
      .agents()
      .then((catalog) => {
        if (cancelled) return;
        const next = readDepartmentGate(catalog, agentKey);
        setGate(next ?? "open");
      })
      .catch(() => {
        if (!cancelled) setGate("open");
      });
    return () => {
      cancelled = true;
    };
  }, [agentKey, allowed, assistant]);

  useEffect(() => {
    if (!settings) return;
    let cancelled = false;
    hub
      .personality(agentKey)
      .then((next) => {
        if (!cancelled) setProfile(next);
      })
      .catch(() => {
        if (!cancelled) setToneError("This personality could not be loaded.");
      });
    return () => {
      cancelled = true;
    };
  }, [settings, agentKey, hub]);

  async function save(choice: { preset: TonePreset } | { roleSummary: string }) {
    setToneError("");
    setTonePending(true);
    try {
      setProfile(await hub.savePersonality(agentKey, choice));
    } catch {
      setToneError("That tone was not saved.");
    } finally {
      setTonePending(false);
    }
  }

  async function turnOn(department: DepartmentGate) {
    setEnabling(true);
    setToneError("");
    try {
      const catalog = await assistant.agents();
      const enabled = catalog.departments.filter((row) => row.enabled).map((row) => row.key);
      const next = enabled.includes(department.key) ? enabled : [...enabled, department.key];
      await assistant.saveDepartments(next);
      setGate({ ...department, enabled: true });
    } catch {
      setToneError("That department was not turned on.");
    } finally {
      setEnabling(false);
    }
  }

  if (!allowed) {
    return <p className="text-sm text-muted">This chat is not available for this role.</p>;
  }

  const messages = oneReply(visibleMessages(thread.detail?.messages ?? []));
  const asked = messages.filter((message) => message.role === "owner").map((message) => message.body);
  const follow = useFollowScroll(`${messages.length}-${thread.live.length}-${thread.sending}`);
  const setSpoken = speaker.setActive;
  useEffect(() => {
    setSpoken(phase === "listening");
  }, [phase, setSpoken]);
  // Do not listen while the agent talks, or the mic hears the agent and answers itself. Listen again the moment it stops.
  useEffect(() => {
    const session = listen.current;
    if (!session || phase !== "listening") return;
    if (speaker.speaking) session.pauseRecognition();
    else session.resumeRecognition();
  }, [phase, speaker.speaking]);

  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const title = label || known?.title || "Desk agent";
  const agent = known ?? { key: agentKey, orb, title, blurb: "Desk agent." };
  const off = isDepartment(gate) && !gate.enabled;
  const status = off ? "Turned off" : "On the desk";
  const liveDraft = thread.outboundDraft ?? null;

  function review(message: AssistantMessage) {
    const fromText = draftFromReply(message.body);
    if (!fromText) return;
    const channel = liveDraft?.body === fromText.body ? liveDraft.channel : fromText.channel;
    setSendDraft({ channel, body: fromText.body });
  }

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-1.5rem)] w-full max-w-lg flex-col md:max-w-xl lg:max-w-4xl 2xl:max-w-5xl">
      <header className="grid grid-cols-[1fr_auto_1fr] items-start gap-2 pb-4">
        <div>
          <Link href="/agents" aria-label="Back to Agents" className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-ink">
            <ChevronLeft size={20} aria-hidden />
          </Link>
        </div>
        <div className="flex flex-col items-center gap-1">
          <AgentOrb agent={orb} state={orbState} size={96} />
          <h1 className="sr-only">{title}</h1>
          <p className="text-sm text-muted">{status}</p>
        </div>
        <div className="flex justify-end">
          {receptionist ? (
            <button
              type="button"
              className="flex items-center gap-1 rounded-full border border-ink/15 px-3 py-1 text-sm"
              onClick={() => setSettings(true)}
            >
              <Settings size={16} aria-hidden /> Settings
            </button>
          ) : null}
        </div>
      </header>
      {receptionist ? (
        <ReceptionistSettings
          open={settings}
          agent={agent}
          profile={profile}
          canEdit={session.role === "owner"}
          pending={tonePending}
          error={toneError}
          onPreset={(preset) => void save({ preset })}
          onDescribe={(roleSummary) => void save({ roleSummary })}
          onClose={() => setSettings(false)}
        />
      ) : null}
      <div className="mt-4 flex-1 space-y-3">
        {gate === "loading" || thread.loading ? <p className="text-sm text-muted">Opening this chat.</p> : null}
        {isDepartment(gate) && !gate.enabled ? (
          <DepartmentOff
            name={gate.name}
            canEnable={canEnableDepartment(session.role)}
            pending={enabling}
            error={toneError}
            onEnable={() => void turnOn(gate)}
          />
        ) : null}
        {!off && !thread.loading && gate !== "loading" ? (
          <div className="space-y-3">
            <WhatCanYouDo disabled={thread.sending} onAsk={(text) => void thread.sendText(text)} />
            {messages.length === 0 ? <p className="text-base font-bold text-ink">Ask {title} about the work on this desk.</p> : null}
          </div>
        ) : null}
        {!off && (messages.length > 0 || thread.sending) ? (
          <>
            <Conversation
              messages={thread.detail?.messages ?? []}
              marks={thread.marks}
              sending={thread.sending}
              waitingApproval={thread.actions.some((item) => item.status === "proposed")}
              error={thread.error}
              onAskAgain={() => void thread.askAgain()}
              onRetry={() => void thread.retry()}
              tools={thread.tools}
              toolsFor={thread.toolsFor}
              onEdit={(id, text) => void thread.editMessage(id, text)}
              onConfirmYes={() => void thread.sendText("Yes")}
              onConfirmNo={() => void thread.sendText("No")}
              onConfirmOther={() => setOtherCue((count) => count + 1)}
            />
            {messages.map((message) =>
              message.role === "assistant" && draftFromReply(message.body) ? (
                <button
                  key={`${message.id}-review`}
                  type="button"
                  className="rounded-full border border-ink/15 px-3 py-1 text-sm"
                  onClick={() => review(message)}
                >
                  Review & send
                </button>
              ) : null,
            )}
          </>
        ) : null}
        <ActionCards
          actions={thread.actions}
          busy={thread.acting || thread.sending}
          onConfirm={(id) => void thread.confirmAction(id)}
          onCancel={(id) => void thread.cancelAction(id)}
          onConfirmAll={() => void thread.confirmAll()}
        />
        {!off && !thread.loading && gate !== "loading" && !thread.sending && !thread.actions.some((item) => item.status === "proposed") ? (
          <SuggestionTiles
            tiles={
              messages.length === 0
                ? tilesFromPrompts(agentChips(agentKey))
                : keepTiles(tilesFromSuggestions(thread.suggestions, 4, asked), agentChips(agentKey), asked, 4, asked.at(-1) ?? "")
            }
            disabled={thread.sending}
            onChoose={(text) => void thread.sendText(text)}
          />
        ) : null}
      </div>
      {sendDraft ? (
        <div className="mt-3">
          <SendConfirm key={`${sendDraft.channel}-${sendDraft.body}`} initial={sendDraft} onClose={() => setSendDraft(null)} />
        </div>
      ) : null}
      <ScrollToBottom show={messages.length > 0 && !follow.atBottom} onClick={follow.jumpToBottom} />
      <MessageComposer
        readBars={() => listen.current?.bars() ?? [0, 0, 0, 0, 0]}
        draft={thread.draft}
        sending={thread.sending}
        phase={phase}
        onDraft={thread.setDraft}
        onSend={() => {
          follow.followNow();
          void thread.send();
        }}
        onStop={thread.stop}
        queue={thread.queue}
        queuePaused={thread.queuePaused}
        onUnqueue={thread.unqueue}
        onResume={thread.resumeQueue}
        onListen={() => {
          speaker.prime();
          void listen.current?.toggle().then(setPhase);
        }}
        agent={orb}
        label={`Ask ${title}`}
        placeholder={`Ask ${title}…`}
        disabled={Boolean(off)}
        fieldId="agent-ask"
        focusNonce={otherCue}
      />
    </div>
  );
}

function DepartmentOff({
  name,
  canEnable,
  pending,
  error,
  onEnable,
}: {
  name: string;
  canEnable: boolean;
  pending: boolean;
  error: string;
  onEnable: () => void;
}) {
  return (
    <div className="glass-tile space-y-3 rounded-3xl p-4">
      <p className="text-sm">{name} is turned off. This chat stays quiet until it is on.</p>
      {canEnable ? (
        <button
          type="button"
          disabled={pending}
          className="rounded-full bg-accent px-3 py-1.5 text-sm text-white disabled:opacity-50"
          onClick={onEnable}
        >
          Turn on {name}
        </button>
      ) : (
        <p className="text-sm text-muted">An owner or admin can turn it on.</p>
      )}
      {error ? <p className="text-sm text-muted">{error}</p> : null}
    </div>
  );
}
