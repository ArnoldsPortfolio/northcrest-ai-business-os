"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbForAgentKey } from "@/components/agent-orb/orb";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import type { AgentProfile } from "@/features/assistant/types";

export function AgentProfileSheet({ profile, onClose }: { profile: AgentProfile | null; onClose: () => void }) {
  return (
    <Sheet
      open={profile !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <SheetContent title={profile?.agent.name ?? "Agent"} className="flex w-full max-w-md flex-col gap-4 overflow-y-auto">
        {profile ? <ProfileBody profile={profile} /> : null}
      </SheetContent>
    </Sheet>
  );
}

function ProfileBody({ profile }: { profile: AgentProfile }) {
  const orb = orbForAgentKey(profile.agent.key);
  return (
    <div className="space-y-4 text-sm">
      {orb ? <AgentOrb agent={orb} state="idle" size={40} /> : null}
      <p>
        Status: <strong>{profile.status}</strong>
      </p>
      <p>Voice: {profile.voice}</p>
      <p>{profile.permissions}</p>
      <section>
        <h2 className="font-medium">Health</h2>
        <p>Last run: {profile.health.lastRunAt ?? "No runs yet"}</p>
        <p>Error rate: {profile.health.errorRate === null ? "Not measured" : profile.health.errorRate}</p>
        <p>Response latency: {profile.health.latencyMs === null ? "Not measured" : `${profile.health.latencyMs} ms`}</p>
        {profile.health.recentErrors.length === 0 ? <p className="text-muted">No recent errors.</p> : null}
      </section>
      <section>
        <h2 className="font-medium">Tools</h2>
        <ul>
          {profile.agent.tools.map((tool) => (
            <li key={tool.name}>
              {tool.name}: {tool.available ? "reads your company data" : "not stored on this desk yet"}
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h2 className="font-medium">Tasks</h2>
        {profile.tasks.current.length === 0 ? <p className="text-muted">Nothing is in progress.</p> : null}
        <ul>
          {profile.tasks.current.map((task) => (
            <li key={task.title}>{task.title}</li>
          ))}
        </ul>
        {profile.tasks.recent.length === 0 ? <p className="text-muted">No recent turns.</p> : null}
        <ul>
          {profile.tasks.recent.map((task) => (
            <li key={task.id}>{task.body}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
