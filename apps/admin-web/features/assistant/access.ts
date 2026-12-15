/** Every signed-in desk role can open the chat. Money tiles stay on their own check. */

const DESK_ROLES = new Set(["owner", "admin", "dispatcher", "technician", "platform_admin"]);

export function canUseAssistant(role: string): boolean {
  return DESK_ROLES.has(role);
}
