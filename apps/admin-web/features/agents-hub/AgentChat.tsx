"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbForAgentKey, orbStateFrom } from "@/components/agent-orb/orb";
import { MessageList } from "@/features/assistant/components/MessageList";
import { ListenButton } from "@/features/assistant/components/ListenButton";
import { canUseAssistant } from "@/features/assistant/access";
import { useAssistantThread } from "@/features/assistant/hooks/use-assistant-thread";
import { useReplySpeaker } from "@/features/assistant/hooks/use-reply-speaker";
import { ListenSession } from "@/features/assistant/listen/listen-session";
import { AnalyserMicMeter } from "@/features/assistant/listen/mic-meter";
import type { ListenPhase } from "@/features/assistant/listen/opening";
import { BrowserSpeechInput } from "@/features/assistant/listen/speech-input";
import { visibleMessages } from "@/features/assistant/view-models";
import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { TonePanel } from "./TonePanel";
import { SendConfirm } from "./SendConfirm";
import { agentChips } from "./chips";
import { hubAgent } from "./agents";
import { prepareAgentChat } from "./open-chat";
import type { Personality, TonePreset } from "./types";

export function AgentChat({ agentKey }: { agentKey: string }) {
  const { session } = useSession();
  const { assistant, voice, hub } = usePorts();
  const allowed = canUseAssistant(session.role);
  const known = hubAgent(agentKey);
  const orb = orbForAgentKey(agentKey) ?? "assistant";
  const [label, setLabel] = useState(known?.title ?? "");
  const [ready, setReady] = useState(false);
  const [phase, setPhase] = useState<ListenPhase>("off");
  const [tone, setTone] = useState(false);
  const [profile, setProfile] = useState<Personality | null>(null);
  const [toneError, setToneError] = useState("");
  const speaker = useReplySpeaker(voice);
  const thread = useAssistantThread(assistant, ready && allowed, speaker.playback, agentKey);
  const sendVoice = useRef(thread.sendVoice);
  sendVoice.current = thread.sendVoice;
  const listen = useRef<ListenSession | null>(null);
  if (listen.current === null) {
    listen.current = new ListenSession(
      new AnalyserMicMeter(),
      new BrowserSpeechInput(),
      (text) => void sendVoice.current(text),
      setPhase,
    );
  }

  useEffect(() => {
    if (known?.title) {
      setLabel(known.title);
      return;
    }
    let cancelled = false;
    assistant
      .profile(agentKey)
      .then((profile) => {
        if (!cancelled) setLabel(profile.agent.name);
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
    prepareAgentChat(assistant, agentKey)
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, [agentKey, allowed, assistant]);

  useEffect(() => {
    if (!tone) return;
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
  }, [tone, agentKey, hub]);

  async function save(choice: { preset: TonePreset } | { roleSummary: string }) {
    setToneError("");
    try {
      setProfile(await hub.savePersonality(agentKey, choice));
    } catch {
      setToneError("That tone was not saved.");
    }
  }

  if (!allowed) {
    return <p className="text-sm text-muted">This chat is not available for this role.</p>;
  }

  const messages = visibleMessages(thread.detail?.messages ?? []);
  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const title = label || known?.title || "Desk agent";
  const agent = known ?? { key: agentKey, orb, title, blurb: "Desk agent." };

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-1.5rem)] w-full max-w-lg flex-col md:max-w-xl">
      <header className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <AgentOrb agent={orb} state={orbState} size={40} />
          <div className="min-w-0">
            <h1 className="truncate text-lg font-semibold">{title}</h1>
            <p className="font-serif text-sm italic text-ink/80">chat</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" className="rounded-full border border-ink/15 px-3 py-1 text-sm" onClick={() => setTone((open) => !open)}>
            Tone
          </button>
          <Link href="/agents" className="text-sm text-muted">
            Agents
          </Link>
        </div>
      </header>
      {tone && profile ? (
        <div className="mt-3">
          <TonePanel
            key={`${agentKey}-${profile.roleSummary}-${profile.energy}-${profile.formality}`}
            agent={agent}
            profile={profile}
            canEdit={session.role === "owner"}
            pending={false}
            error={toneError}
            onPreset={(preset) => void save({ preset })}
            onDescribe={(roleSummary) => void save({ roleSummary })}
            onClose={() => setTone(false)}
          />
        </div>
      ) : null}
      <div className="mt-4 flex-1 space-y-3">
        {thread.loading ? <p className="text-sm text-muted">Opening this chat.</p> : null}
        {!thread.loading && messages.length === 0 ? (
          <p className="text-sm text-muted">Ask {title} about the work on this desk. Nothing is sent until you confirm.</p>
        ) : null}
        {!thread.loading && messages.length > 0 ? <MessageList messages={thread.detail?.messages ?? []} /> : null}
        {thread.sending ? <p className="text-sm text-muted">{thread.live || "Typing"}</p> : null}
        {thread.error ? <p className="text-sm text-muted">{thread.error}</p> : null}
        <div className="flex gap-2 overflow-x-auto" aria-label="Suggestions">
          {agentChips(agentKey).map((chip) => (
            <button
              key={chip}
              type="button"
              className="shrink-0 rounded-full border border-ink/15 bg-ink/10 px-3 py-1.5 text-sm"
              onClick={() => void thread.sendText(chip)}
            >
              {chip}
            </button>
          ))}
        </div>
        <SendConfirm />
      </div>
      <form
        className="glass-tile sticky bottom-0 z-20 mt-3 flex items-center gap-2 rounded-full py-1.5 pl-4 pr-1.5"
        onSubmit={(event) => {
          event.preventDefault();
          void thread.send();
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
          className="min-w-0 flex-1 bg-transparent py-2 text-sm outline-none placeholder:text-muted"
        />
        <ListenButton phase={phase} onToggle={() => void listen.current?.toggle().then(setPhase)} agent={orb} appearance="mic" />
      </form>
    </div>
  );
}
