/** Maps a failed sign-in to a sentence an owner can act on. The raw response stays off the page. */

export function signInError(reason: unknown): string {
  const raw = reason instanceof Error ? reason.message : "";
  const text = raw.toLowerCase();
  if (text.includes("failed to fetch") || text.includes("networkerror") || text.includes("load failed")) {
    return "We couldn't reach North Crest. Check your connection and try again.";
  }
  if (text.includes("too many") || text.includes("429")) {
    return "Too many sign-in attempts. Wait a bit and try again.";
  }
  if (text.includes("unknown email") || text.includes("password") || text.includes("401") || text.includes("unauthorized")) {
    return "That email and password don't match. Check them and try again.";
  }
  return "We couldn't sign you in. Try again in a moment.";
}
