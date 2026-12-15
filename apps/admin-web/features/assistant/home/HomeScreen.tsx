"use client";

import { orbStateFrom } from "@/components/agent-orb/orb";
import { SendConfirm } from "@/features/agents-hub/SendConfirm";
import { StatusStrip } from "@/features/agents-hub/StatusStrip";
import { TonePanel } from "@/features/agents-hub/TonePanel";
import { activeLine } from "@/features/agents-hub/activity";
import { draftFromReply } from "@/features/agents-hub/drafts";
import type { Personality, TonePreset } from "@/features/agents-hub/types";
import { canUseAssistant } from "@/features/assistant/access";
import { MessageBubble } from "@/features/assistant/components/MessageBubble";
import { MessageList } from "@/features/assistant/components/MessageList";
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
import { HOME_CHIPS, quickTarget, showAssistantThread } from "./actions";
import { greetingLine } from "./greeting";

export function HomeScreen() {
  const { session } = useSession();
  const router = useRouter();
  const ports = usePorts();
  const runtime = useAssistantRuntime();
  const money = canSeeMoney(session.role);
  const glance = useResource(() => ports.glance.load({ money, leads: canReadLeads(session.role) }), `home-glance-${session.role}`, 15_000);
  const metrics = useResource(() => ports.metrics.getAgentMetrics(), "home-metrics", 15_000);
  const updates = useResource(() => ports.fleet.getUpdates(), "home-updates", 15_000);
  const { thread, phase, speaker } = runtime;
  const messages = visibleMessages(thread.detail?.messages ?? []);
  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const line = activeLine(metrics.status === "ready" ? metrics.data : [], updates.status === "ready" ? updates.data : []);
  const [tone, setTone] = useState(false);
  const [profile, setProfile] = useState<Personality | null>(null);
  const [toneError, setToneError] = useState("");
  const [pending, setPending] = useState("");
  const [sendDraft, setSendDraft] = useState<{ channel: string; body: string } | null>(null);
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
      <div className="mx-auto flex w-full max-w-lg flex-col gap-6">
        <HomeHeader state="idle" status="Not available" />
        <p className="text-sm text-muted">The Personal Assistant is not available for this role.</p>
        <Link href="/dashboard" className="text-sm underline">
          Command Center
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-1.5rem)] w-full max-w-lg flex-col md:max-w-xl">
      <HomeHeader
        state={orbState}
        status="On the desk"
        extra={
          <button type="button" className="rounded-full border border-ink/15 px-3 py-1 text-sm" onClick={() => setTone((open) => !open)}>
            Tone
          </button>
        }
      />
      {tone ? (
        <HomeTone profile={profile} error={toneError} onClose={() => setTone(false)} onProfile={setProfile} onError={setToneError} />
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
            onChip={ask}
            chips={HOME_CHIPS}
          />
        ) : null}
      </div>
      {thread.error ? <p className="mt-2 text-xs text-muted">{thread.error}</p> : null}
      <div className="mt-4">
        <StatusStrip text={line.text} active={line.orb} />
      </div>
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

function HomeTone({
  profile,
  error,
  onClose,
  onProfile,
  onError,
}: {
  profile: Personality | null;
  error: string;
  onClose: () => void;
  onProfile: (profile: Personality) => void;
  onError: (message: string) => void;
}) {
  const { hub } = usePorts();
  const { session } = useSession();
  useEffect(() => {
    if (profile) return;
    let cancelled = false;
    hub
      .personality("personal-assistant")
      .then((next) => {
        if (!cancelled) onProfile(next);
      })
      .catch(() => {
        if (!cancelled) onError("This personality could not be loaded.");
      });
    return () => {
      cancelled = true;
    };
  }, [hub, onError, onProfile, profile]);

  async function save(choice: { preset: TonePreset } | { roleSummary: string }) {
    onError("");
    try {
      onProfile(await hub.savePersonality("personal-assistant", choice));
    } catch {
      onError("That tone was not saved.");
    }
  }

  if (!profile) return <p className="mt-3 text-sm text-muted">{error || "Opening tone."}</p>;
  return (
    <div className="mt-3">
      <TonePanel
        key={`${profile.roleSummary}-${profile.energy}-${profile.formality}`}
        agent={{ key: "personal-assistant", orb: "assistant", title: "Personal Assistant", blurb: "Keeps the owner's day in order." }}
        profile={profile}
        canEdit={session.role === "owner"}
        pending={false}
        error={error}
        onPreset={(preset) => void save({ preset })}
        onDescribe={(roleSummary) => void save({ roleSummary })}
        onClose={onClose}
      />
    </div>
  );
}
