/** Checks for the reset-password form. They match the server rules. */

export function resetPasswordProblem(next: string, again: string): string {
  if (next.length < 10) return "Use at least 10 characters.";
  if (/\s/.test(next)) return "Passwords cannot include spaces.";
  if (next !== again) return "The two new passwords are not the same.";
  return "";
}

export function resetProblemText(raw: string): string {
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // not JSON
  }
  if (raw.toLowerCase().includes("too many") || raw.includes("429")) {
    return "Too many attempts. Wait a bit and try again.";
  }
  return "Could not reset the password.";
}

export const FORGOT_CONFIRMATION = "If that email is on file, we sent a reset link.";
