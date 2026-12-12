/** Owner and dispatcher may chat. Technicians and platform admins have no access. */

export function canUseAssistant(role: string): boolean {
  return role === "owner" || role === "dispatcher";
}
