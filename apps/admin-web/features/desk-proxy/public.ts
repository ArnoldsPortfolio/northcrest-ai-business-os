import { cleanProxySegments, proxyNotFound, proxyTargetUrl } from "./allowlist";

const PUBLIC_ROOTS = new Set(["f", "pay", "unsubscribe", "webhooks"]);

/**
 * Mail OAuth returns land on PUBLIC_BASE_URL. Only `/v1/mail/{provider}/callback`
 * is public. Start, status, sync, and the rest of the inbox stay on `/api/backend`.
 * Outlook uses the same callback shape when that route is present.
 */
const MAIL_OAUTH_PROVIDERS = new Set(["gmail", "outlook"]);

/** Public pages and webhooks that live on PUBLIC_BASE_URL. Staff /v1 routes stay on /api/backend. */
export class PublicDeskProxyAllowlist {
  target(apiUrl: string, segments: readonly string[], search: string): string | null {
    const cleaned = cleanProxySegments(segments);
    if (cleaned === null) return null;
    if (!this.allows(cleaned)) return null;
    return proxyTargetUrl(apiUrl, cleaned, search);
  }

  private allows(segments: readonly string[]): boolean {
    if (segments[0] !== "v1") return false;
    if (this.isPublicRoot(segments)) return true;
    return this.isMailOAuthCallback(segments);
  }

  private isPublicRoot(segments: readonly string[]): boolean {
    return segments.length >= 3 && PUBLIC_ROOTS.has(segments[1]);
  }

  private isMailOAuthCallback(segments: readonly string[]): boolean {
    return segments.length === 4 && segments[1] === "mail" && MAIL_OAUTH_PROVIDERS.has(segments[2]) && segments[3] === "callback";
  }
}

const ALLOWED = new PublicDeskProxyAllowlist();

export function publicProxyTarget(apiUrl: string, segments: readonly string[], search: string): string | null {
  return ALLOWED.target(apiUrl, segments, search);
}

export { proxyNotFound };
