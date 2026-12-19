const SEGMENT = /^[A-Za-z0-9_-]+$/;

export function cleanProxySegments(segments: readonly string[]): string[] | null {
  const cleaned: string[] = [];
  for (const segment of segments) {
    if (segment === "") continue;
    if (!SEGMENT.test(segment)) return null;
    cleaned.push(segment);
  }
  return cleaned;
}

export function proxyTargetUrl(apiUrl: string, segments: readonly string[], search: string): string {
  const base = apiUrl.replace(/\/+$/, "");
  return `${base}/${segments.join("/")}${search}`;
}

/** Forwards /health and /v1/* only. Anything else never leaves the desk. */
export class DeskProxyAllowlist {
  target(apiUrl: string, segments: readonly string[], search: string): string | null {
    const cleaned = cleanProxySegments(segments);
    if (cleaned === null) return null;
    if (!this.allows(cleaned)) return null;
    return proxyTargetUrl(apiUrl, cleaned, search);
  }

  private allows(segments: readonly string[]): boolean {
    if (segments.length === 0) return false;
    if (segments[0] === "health") return segments.length === 1;
    if (segments[0] !== "v1") return false;
    return segments.length > 1;
  }
}

const ALLOWED = new DeskProxyAllowlist();

export function deskProxyTarget(apiUrl: string, segments: readonly string[], search: string): string | null {
  return ALLOWED.target(apiUrl, segments, search);
}

export function proxyNotFound(): Response {
  return Response.json({ detail: "Not found" }, { status: 404 });
}
