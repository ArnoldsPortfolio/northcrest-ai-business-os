/** Who can open the team screen. The server is the real check. */

export function canManageTeam(role: string): boolean {
  return role === "owner";
}

export const ASSIGNABLE_ROLES = [
  { id: "owner", label: "Owner", hint: "Full access, including people and money" },
  { id: "admin", label: "Admin", hint: "Leads and the schedule. No money and no team changes" },
  { id: "technician", label: "Technician", hint: "Their jobs and job status only" },
] as const;

export function roleChoices(role: string, label: string): { id: string; label: string }[] {
  const known = ASSIGNABLE_ROLES.some((item) => item.id === role);
  if (known) return ASSIGNABLE_ROLES.map((item) => ({ id: item.id, label: item.label }));
  return [{ id: role, label }, ...ASSIGNABLE_ROLES.map((item) => ({ id: item.id, label: item.label }))];
}
