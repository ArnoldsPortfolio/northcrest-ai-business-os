/** Turns an API failure into one sentence. A raw body is never shown. */

const JARGON = /\b(tenant|webhook|node|catalog|endpoint|langgraph)\b|F\d{1,2}/i;

export function plainFailure(reason: unknown): string {
  const raw = reason instanceof Error ? reason.message : "";
  const detail = readDetail(raw);
  if (detail && !JARGON.test(detail)) return detail;
  const text = raw.toLowerCase();
  if (text.includes("failed to fetch") || text.includes("networkerror") || text.includes("load failed")) {
    return "We couldn't save that. Check your connection and try again.";
  }
  return "We couldn't save that. Try again in a moment.";
}

function readDetail(raw: string): string {
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    return typeof parsed.detail === "string" ? parsed.detail : "";
  } catch {
    return "";
  }
}
