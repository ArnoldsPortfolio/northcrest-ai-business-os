/** Checks for the create-account form. They match the server rules. */

export type SignupFields = {
  full_name: string;
  company_name: string;
  email: string;
  password: string;
};

export const blankSignupFields: SignupFields = {
  full_name: "",
  company_name: "",
  email: "",
  password: "",
};

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function signupProblem(fields: SignupFields): string {
  if (!fields.company_name.trim()) return "Add your company name.";
  if (!fields.full_name.trim()) return "Add your name.";
  if (!EMAIL.test(fields.email.trim())) return "Add an email address we can reach you at.";
  if (fields.password.length < 10) return "Use at least 10 characters.";
  if (/\s/.test(fields.password)) return "Passwords cannot include spaces.";
  return "";
}

export function signupError(reason: unknown): string {
  const raw = reason instanceof Error ? reason.message : "";
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // not JSON
  }
  const text = raw.toLowerCase();
  if (text.includes("failed to fetch") || text.includes("networkerror") || text.includes("load failed")) {
    return "We couldn't reach North Crest. Check your connection and try again.";
  }
  if (text.includes("too many") || raw.includes("429")) {
    return "Too many attempts. Wait a bit and try again.";
  }
  if (text.includes("already has an account") || raw.includes("409")) {
    return "That email already has an account. Sign in or use another email.";
  }
  return "Could not create the account. Try again in a moment.";
}
