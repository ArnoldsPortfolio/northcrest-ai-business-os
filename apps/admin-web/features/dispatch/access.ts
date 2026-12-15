/** Owners and dispatchers manage the shared board. Technicians read their own jobs. */

export function canManageDispatch(role: string): boolean {
  return role === "owner" || role === "admin" || role === "dispatcher";
}
