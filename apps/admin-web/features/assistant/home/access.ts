/** Money tiles follow the same roles that can open invoices. Leads follow the lead list. */

export function canSeeMoney(role: string): boolean {
  return role === "owner" || role === "dispatcher" || role === "platform_admin";
}

export function canReadLeads(role: string): boolean {
  return role === "owner" || role === "admin" || role === "dispatcher" || role === "platform_admin";
}

export function canReadHomeOverview(role: string): boolean {
  return canReadLeads(role);
}
