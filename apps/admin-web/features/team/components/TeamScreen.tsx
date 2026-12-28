"use client";

import { UserAvatar } from "@/components/user-avatar/UserAvatar";
import { ASSIGNABLE_ROLES, roleChoices } from "@/features/team/access";
import type { PendingInviteRow, TeamMemberRow } from "@/features/team/types";
import { useState } from "react";

type InviteInput = { email: string; role: string; fullName: string };

type Props = {
  members: TeamMemberRow[];
  invites: PendingInviteRow[];
  notice: string;
  error: string;
  onInvite: (input: InviteInput) => void;
  onRole: (userId: string, role: string) => void;
  onRemove: (userId: string) => void;
  onRevoke: (inviteId: string) => void;
};

export function TeamScreen(props: Props) {
  return (
    <section data-team-screen className="space-y-4 rounded-3xl border border-line glass-card p-4">
      <header>
        <h2 className="text-xl font-semibold">Team</h2>
        <p className="mt-1 text-sm text-muted">
          Invite someone by email. They choose a password and join this company. The link works once and expires in 7 days.
        </p>
      </header>
      <InviteForm onInvite={props.onInvite} />
      {props.notice ? <p className="text-sm">{props.notice}</p> : null}
      {props.error ? <p className="text-sm">{props.error}</p> : null}
      <MemberList members={props.members} onRole={props.onRole} onRemove={props.onRemove} />
      <InviteList invites={props.invites} onRevoke={props.onRevoke} />
    </section>
  );
}

function InviteForm({ onInvite }: { onInvite: (input: InviteInput) => void }) {
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState("technician");

  return (
    <form
      className="grid gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onInvite({ email, role, fullName });
      }}
    >
      <label className="text-sm">
        Name
        <input
          className="mt-1 w-full rounded-xl border border-line bg-transparent px-3 py-2"
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
        />
      </label>
      <label className="text-sm">
        Email
        <input
          type="email"
          required
          className="mt-1 w-full rounded-xl border border-line bg-transparent px-3 py-2"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
      </label>
      <label className="text-sm">
        Role
        <select
          aria-label="Role"
          className="mt-1 w-full rounded-xl border border-line bg-transparent px-3 py-2"
          value={role}
          onChange={(event) => setRole(event.target.value)}
        >
          {ASSIGNABLE_ROLES.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label} — {item.hint}
            </option>
          ))}
        </select>
      </label>
      <button type="submit" className="rounded-full bg-accent-strong px-4 py-2 text-sm text-white">
        Send invitation
      </button>
    </form>
  );
}

function MemberList({
  members,
  onRole,
  onRemove,
}: {
  members: TeamMemberRow[];
  onRole: (userId: string, role: string) => void;
  onRemove: (userId: string) => void;
}) {
  return (
    <div>
      <h3 className="text-sm font-semibold">People</h3>
      <ul className="mt-2 space-y-2">
        {members.map((member) => (
          <MemberRow key={member.id} member={member} onRole={onRole} onRemove={onRemove} />
        ))}
      </ul>
    </div>
  );
}

function MemberRow({
  member,
  onRole,
  onRemove,
}: {
  member: TeamMemberRow;
  onRole: (userId: string, role: string) => void;
  onRemove: (userId: string) => void;
}) {
  return (
    <li data-member={member.email} className="rounded-2xl border border-line p-3 text-sm">
      <div className="flex items-center gap-3">
        <span className="grid h-10 w-10 shrink-0 place-items-center overflow-hidden rounded-full border border-ink/20 text-xs font-semibold">
          <UserAvatar name={member.fullName} avatarUrl={member.avatarUrl} />
        </span>
        <div>
          <p className="font-medium">{member.fullName}</p>
          <p className="text-muted">{member.email}</p>
        </div>
      </div>
      <label className="mt-2 block">
        Role
        <select
          aria-label={`Role for ${member.fullName}`}
          className="mt-1 w-full rounded-xl border border-line bg-transparent px-3 py-2"
          value={member.role}
          disabled={member.lastOwner}
          onChange={(event) => onRole(member.id, event.target.value)}
        >
          {roleChoices(member.role, member.roleLabel).map((item) => (
            <option key={item.id} value={item.id}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
      {member.lastOwner ? <p className="mt-2 text-muted">A company needs one owner.</p> : null}
      <button type="button" className="mt-2 min-h-10 text-sm underline" disabled={member.lastOwner} onClick={() => onRemove(member.id)}>
        Remove from company
      </button>
    </li>
  );
}

function InviteList({ invites, onRevoke }: { invites: PendingInviteRow[]; onRevoke: (inviteId: string) => void }) {
  return (
    <div>
      <h3 className="text-sm font-semibold">Pending invitations</h3>
      {invites.length === 0 ? <p className="mt-2 text-sm text-muted">No invitations waiting.</p> : null}
      <ul className="mt-2 space-y-2">
        {invites.map((invite) => (
          <li key={invite.id} data-invite={invite.email} className="flex items-center justify-between gap-3 text-sm">
            <span>
              {invite.email} · {invite.roleLabel}
            </span>
            <button type="button" className="min-h-10 underline" onClick={() => onRevoke(invite.id)}>
              Revoke
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
