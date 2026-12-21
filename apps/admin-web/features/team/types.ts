export type TeamMemberRow = {
  id: string;
  fullName: string;
  email: string;
  role: string;
  roleLabel: string;
  lastOwner: boolean;
  avatarUrl?: string | null;
};

export type PendingInviteRow = {
  id: string;
  email: string;
  roleLabel: string;
  expiresAt: string;
};

export type DirectoryDto = {
  members: {
    id: string;
    full_name: string;
    email: string;
    role: string;
    role_label: string;
    last_owner: boolean;
    avatar_url?: string | null;
  }[];
  invites: { id: string; email: string; role_label: string; expires_at: string }[];
};

export function toDirectory(dto: DirectoryDto): { members: TeamMemberRow[]; invites: PendingInviteRow[] } {
  return {
    members: dto.members.map((row) => ({
      id: row.id,
      fullName: row.full_name,
      email: row.email,
      role: row.role,
      roleLabel: row.role_label,
      lastOwner: row.last_owner,
      avatarUrl: row.avatar_url ?? null,
    })),
    invites: dto.invites.map((row) => ({
      id: row.id,
      email: row.email,
      roleLabel: row.role_label,
      expiresAt: row.expires_at,
    })),
  };
}
