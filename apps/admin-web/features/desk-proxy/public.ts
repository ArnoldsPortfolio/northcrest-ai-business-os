import { cleanProxySegments, proxyNotFound, proxyTargetUrl } from "./allowlist";

const PUBLIC_ROOTS = new Set(["f", "pay", "unsubscribe", "webhooks"]);

/** Public pages and webhooks that live on PUBLIC_BASE_URL. Staff /v1 routes stay on /api/backend. */
export class PublicDeskProxyAllowlist {
  target(apiUrl: string, segments: readonly string[], search: string): string | null {
    const cleaned = cleanProxySegments(segments);
    if (cleaned === null) return null;
    if (!this.allows(cleaned)) return null;
    return proxyTargetUrl(apiUrl, cleaned, search);
  }

  private allows(segments: readonly string[]): boolean {
    if (segments.length < 3) return false;
    if (segments[0] !== "v1") return false;
    return PUBLIC_ROOTS.has(segments[1]);
  }
}

const ALLOWED = new PublicDeskProxyAllowlist();

export function publicProxyTarget(apiUrl: string, segments: readonly string[], search: string): string | null {
  return ALLOWED.target(apiUrl, segments, search);
}

export { proxyNotFound };
