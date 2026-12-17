"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbForAgentKey, orbStateFrom } from "@/components/agent-orb/orb";
import { canUseAssistant } from "@/features/assistant/access";
import { ActionCards } from "@/features/assistant/components/ActionCards";
import { HistoryButton, HistoryPanel, RecentChats } from "@/features/assistant/components/ChatHistoryPanel";
import { ListenButton } from "@/features/assistant/components/ListenButton";
import { MessageBubble } from "@/features/assistant/components/MessageBubble";
import { SuggestionTiles, keepTiles, tilesFromPrompts, tilesFromSuggestions } from "@/features/assistant/components/SuggestionTiles";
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
  const [historyOpen, setHistoryOpen] = useState(false);
  const [profile, setProfile] = useState<Personality | null>(null);
  const [toneError, setToneError] = useState("");
  const [tonePending, setTonePending] = useState(false);
  const [sendDraft, setSendDraft] = useState<OutboundDraft | null>(null);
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
      <header className="flex items-center gap-2">
        <Link href="/agents" aria-label="Back to Agents" className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-ink">
          <ChevronLeft size={20} aria-hidden />
        </Link>
        <AgentOrb agent={orb} state={orbState} size={40} />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-lg font-semibold">{title}</h1>
          <p className="text-xs text-muted">{status}</p>
        </div>
        {receptionist ? (
          <button
            type="button"
            className="flex items-center gap-1 rounded-full border border-ink/15 px-3 py-1 text-sm"
            onClick={() => setSettings(true)}
          >
            <Settings size={16} aria-hidden /> Settings
          </button>
        ) : null}
        <HistoryButton open={historyOpen} onToggle={() => setHistoryOpen((open) => !open)} />
      </header>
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
        {!off && !thread.loading && gate !== "loading" && messages.length === 0 ? (
          <p className="text-sm text-muted">Ask {title} about the work on this desk.</p>
        ) : null}
        {!off && messages.length > 0 ? (
          <div aria-live="polite" className="space-y-3">
            {messages.map((message) => (
              <div key={message.id} className="space-y-2">
                <MessageBubble message={message} />
                {message.role === "assistant" && draftFromReply(message.body) ? (
                  <button type="button" className="rounded-full border border-ink/15 px-3 py-1 text-sm" onClick={() => review(message)}>
                    Review & send
                  </button>
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
        {thread.sending ? <p className="text-sm text-muted">{thread.live || "Typing"}</p> : null}
        {thread.error ? <p className="text-sm text-muted">{thread.error}</p> : null}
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
                : keepTiles(tilesFromSuggestions(thread.suggestions, 3, asked), agentChips(agentKey), asked)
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
      <form
        className="glass-tile sticky bottom-0 z-20 mt-3 flex items-center gap-2 rounded-full py-1.5 pl-4 pr-1.5 focus-within:ring-1 focus-within:ring-ink/25"
        onSubmit={(event) => {
          event.preventDefault();
          if (!off) void thread.send();
        }}
      >
        <label className="sr-only" htmlFor="agent-ask">
          Ask {title}
        </label>
        <input
          id="agent-ask"
          value={thread.draft}
          onChange={(event) => thread.setDraft(event.target.value)}
          placeholder={`Ask ${title}…`}
          disabled={Boolean(off)}
          className="min-w-0 flex-1 bg-transparent py-2 text-sm outline-none focus-visible:outline-none placeholder:text-muted"
        />
        <ListenButton phase={phase} onToggle={() => void listen.current?.toggle().then(setPhase)} agent={orb} appearance="mic" />
      </form>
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
          className="rounded-full bg-ink px-3 py-1.5 text-sm text-paper disabled:opacity-50"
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
