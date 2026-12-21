import { cleanProxySegments, proxyNotFound, proxyTargetUrl } from "./allowlist";

const PUBLIC_ROOTS = new Set(["f", "pay", "unsubscribe", "webhooks", "sms-policy"]);

/**
 * Mail OAuth returns land on PUBLIC_BASE_URL. Only `/v1/mail/{provider}/callback`
 * is public. Start, status, sync, and the rest of the inbox stay on `/api/backend`.
 * Outlook uses the same `/v1/mail/outlook/callback` shape.
 */
const MAIL_OAUTH_PROVIDERS = new Set(["gmail", "outlook"]);

/**
 * CRM and books OAuth returns land on PUBLIC_BASE_URL. Only the exact callback
 * for a known provider is public. Start, export, sync, and disconnect stay on
 * `/api/backend`. The API binds the company from the signed 10-minute `state`.
 */
const CONNECTION_OAUTH_PROVIDERS = new Set(["hubspot", "salesforce", "jobber", "quickbooks"]);

/** Meta ads sign-in returns to PUBLIC_BASE_URL. Only `/v1/ads/meta/callback` is public; the rest stays on `/api/backend`. */
const ADS_OAUTH_PROVIDERS = new Set(["meta"]);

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
    if (this.isMailOAuthCallback(segments)) return true;
    if (this.isConnectionOAuthCallback(segments)) return true;
    if (this.isAdsOAuthCallback(segments)) return true;
    return this.isBankFeedCallback(segments);
  }

  private isPublicRoot(segments: readonly string[]): boolean {
    return segments.length >= 3 && PUBLIC_ROOTS.has(segments[1]);
  }

  private isMailOAuthCallback(segments: readonly string[]): boolean {
    return segments.length === 4 && segments[1] === "mail" && MAIL_OAUTH_PROVIDERS.has(segments[2]) && segments[3] === "callback";
  }

  private isConnectionOAuthCallback(segments: readonly string[]): boolean {
    return (
      segments.length === 4 && segments[1] === "connections" && CONNECTION_OAUTH_PROVIDERS.has(segments[2]) && segments[3] === "callback"
    );
  }

  private isAdsOAuthCallback(segments: readonly string[]): boolean {
    return segments.length === 4 && segments[1] === "ads" && ADS_OAUTH_PROVIDERS.has(segments[2]) && segments[3] === "callback";
  }

  private isBankFeedCallback(segments: readonly string[]): boolean {
    return segments.length === 3 && segments[1] === "bank-feed" && segments[2] === "callback";
  }
}

const ALLOWED = new PublicDeskProxyAllowlist();

export function publicProxyTarget(apiUrl: string, segments: readonly string[], search: string): string | null {
  return ALLOWED.target(apiUrl, segments, search);
}

export { proxyNotFound };
