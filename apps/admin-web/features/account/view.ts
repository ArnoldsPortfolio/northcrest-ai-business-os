/** Checks for the change-password form. They match the server's rules, so most mistakes are caught before sending. */

export function passwordProblem(current: string, next: string, again: string): string {
  if (!current) return "Type your current password.";
  if (next.length < 10) return "Use at least 10 characters.";
  if (/\s/.test(next)) return "Passwords cannot include spaces.";
  if (next === current) return "Choose a different password from the current one.";
  if (next !== again) return "The two new passwords are not the same.";
  return "";
}

/** The server answers with {"detail": "..."}. Show only the sentence. */
export function problemText(raw: string): string {
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // not JSON
  }
  return "Could not change the password.";
}
