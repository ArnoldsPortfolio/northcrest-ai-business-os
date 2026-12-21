"use client";

import { useSession } from "@/features/shell/session-context";
import { canManageTeam } from "@/features/team/access";
import { TeamScreen } from "@/features/team/components/TeamScreen";
import { inviteNotice } from "@/features/team/invite-notice";
import { type DirectoryDto, toDirectory } from "@/features/team/types";
import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";

export function TeamSettings() {
  const { session } = useSession();
  const [directory, setDirectory] = useState<ReturnType<typeof toDirectory> | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<DirectoryDto>("/v1/team")
      .then((row) => setDirectory(toDirectory(row)))
      .catch(() => setError("Could not load the team."));
  }, []);

  // avatarUrl is not read in the body. A new photo should reload this list on the same page.
  // biome-ignore lint/correctness/useExhaustiveDependencies: reload when this person's photo changes
  useEffect(() => {
    if (!canManageTeam(session.role)) return;
    load();
  }, [load, session.role, session.avatarUrl]);

  if (!canManageTeam(session.role)) return null;
  if (!directory) return error ? <p className="text-sm">{error}</p> : null;

  async function invite(input: { email: string; role: string; fullName: string }) {
    setError("");
    setNotice("");
    try {
      const created = await api<{ accept_url?: string; emailed?: boolean }>("/v1/team/invites", {
        method: "POST",
        body: JSON.stringify({ email: input.email, role: input.role, full_name: input.fullName }),
      });
      setNotice(inviteNotice(created));
      load();
    } catch {
      setError("Could not send that invitation.");
    }
  }

  async function changeRole(userId: string, role: string) {
    setError("");
    try {
      await api(`/v1/team/members/${userId}`, { method: "PATCH", body: JSON.stringify({ role }) });
      load();
    } catch {
      setError("Could not change that role.");
    }
  }

  async function remove(userId: string) {
    setError("");
    try {
      await api(`/v1/team/members/${userId}`, { method: "DELETE" });
      load();
    } catch {
      setError("Could not remove that person.");
    }
  }

  async function revoke(inviteId: string) {
    setError("");
    try {
      await api(`/v1/team/invites/${inviteId}/revoke`, { method: "POST" });
      load();
    } catch {
      setError("Could not revoke that invitation.");
    }
  }

  return (
    <TeamScreen
      members={directory.members}
      invites={directory.invites}
      notice={notice}
      error={error}
      onInvite={invite}
      onRole={changeRole}
      onRemove={remove}
      onRevoke={revoke}
    />
  );
}
