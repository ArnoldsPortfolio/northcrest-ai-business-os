/** Turns a raw failure into a calm sentence. Never shows a stack trace or a status code. */
export function friendlyError(raw: string): string {
  const text = raw.toLowerCase();
  if (text.includes("failed to fetch") || text.includes("network") || text.includes("load failed") || text.includes("fetch")) {
    return "The connection was interrupted. Your message is still here, and you can try again.";
  }
  if (text.includes("not sent")) return "I couldn't send that one. Your message is still here.";
  if (text.includes("owner") || text.includes("forbidden") || text.includes("not allowed")) return "That isn't available for your role.";
  return "Something interrupted the response. You can try again.";
}
