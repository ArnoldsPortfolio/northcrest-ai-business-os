/** Auto-refresh stays off while the tab is hidden so a sleeping database is not kept awake. */
export const REFRESH_MS = 30_000;

export function shouldAutoRefresh(visibility: string): boolean {
  return visibility !== "hidden";
}

export function formatLocalTime(value: Date): string {
  return value.toLocaleString();
}

export function observabilityPath(level: string, category: string): string {
  const params = new URLSearchParams();
  if (level) params.set("level", level);
  if (category) params.set("category", category);
  const query = params.toString();
  return query ? `/v1/admin/observability?${query}` : "/v1/admin/observability";
}
