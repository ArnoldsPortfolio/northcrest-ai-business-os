"use client";

import { orbStateFrom } from "@/components/agent-orb/orb";
import { MessageList } from "@/features/assistant/components/MessageList";
import { canUseAssistant } from "@/features/assistant/access";
import { useAssistantRuntime } from "@/features/assistant/runtime";
import { visibleMessages } from "@/features/assistant/view-models";
import { StatusStrip } from "@/features/agents-hub/StatusStrip";
import { activeLine } from "@/features/agents-hub/activity";
import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { HOME_CHIPS, quickTarget } from "./actions";
import { SendConfirm } from "@/features/agents-hub/SendConfirm";
import { TonePanel } from "@/features/agents-hub/TonePanel";
import type { Personality, TonePreset } from "@/features/agents-hub/types";
import { useEffect, useState } from "react";
import { AskBar } from "./AskBar";
import { canReadLeads, canSeeMoney } from "./access";
import { greetingLine } from "./greeting";
import { HomeHeader } from "./HomeHeader";
import { HomeHero } from "./HomeHero";

export function HomeScreen() {
  const { session } = useSession();
  const router = useRouter();
  const ports = usePorts();
  const runtime = useAssistantRuntime();
  const money = canSeeMoney(session.role);
  const glance = useResource(
    () => ports.glance.load({ money, leads: canReadLeads(session.role) }),
    `home-glance-${session.role}`,
    15_000,
  );
  const metrics = useResource(() => ports.metrics.getAgentMetrics(), "home-metrics", 15_000);
  const updates = useResource(() => ports.fleet.getUpdates(), "home-updates", 15_000);
  const { thread, phase, speaker } = runtime;
  const messages = visibleMessages(thread.detail?.messages ?? []);
  const chatting = messages.length > 0;
  const orbState = orbStateFrom(phase === "listening", speaker.speaking);
  const line = activeLine(metrics.status === "ready" ? metrics.data : [], updates.status === "ready" ? updates.data : []);
  const [tone, setTone] = useState(false);
  const [profile, setProfile] = useState<Personality | null>(null);
  const [toneError, setToneError] = useState("");

  function ask(text: string) {
    void thread.sendText(text);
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
      <div className="mx-auto flex w-full max-w-lg flex-col gap-6">
        <HomeHeader orb={false} state="idle" />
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
          orb={chatting}
          state={orbState}
          extra={
            <button type="button" className="rounded-full border border-ink/15 px-3 py-1 text-sm" onClick={() => setTone((open) => !open)}>
              Tone
            </button>
          }
        />
        {tone ? (
          <HomeTone
            profile={profile}
            error={toneError}
            onClose={() => setTone(false)}
            onProfile={setProfile}
            onError={setToneError}
          />
        ) : null}
        <div className="mt-3">
          <SendConfirm />
        </div>
      <div className="mt-4 flex-1">
        {chatting ? (
          <div className="space-y-3">
            <MessageList messages={thread.detail?.messages ?? []} />
            {thread.sending ? <p className="text-sm text-muted">{thread.live || "Assistant is typing"}</p> : null}
          </div>
        ) : (
          <HomeHero
            hello={greetingLine(session.userName, new Date())}
            glance={glance.status === "ready" ? glance.data : null}
            loading={glance.status === "loading"}
            showOwed={money}
            orbState={orbState}
            onQuick={onQuick}
            onChip={ask}
            chips={HOME_CHIPS}
          />
        )}
      </div>
      {thread.error ? <p className="mt-2 text-xs text-muted">{thread.error}</p> : null}
      <div className="mt-4">
        <StatusStrip text={line.text} active={line.orb} />
      </div>
      <AskBar
        draft={thread.draft}
        sending={thread.sending}
        phase={phase}
        onDraft={thread.setDraft}
        onSend={() => void thread.send()}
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
