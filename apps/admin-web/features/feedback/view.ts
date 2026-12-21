/** The Tell us what you think form: what we ask, and plain checking before anything is sent. */

export const FEEDBACK_CATEGORIES = [
  { value: "general", label: "General" },
  { value: "feature_idea", label: "Feature Idea" },
  { value: "bug_report", label: "Bug Report" },
  { value: "experience", label: "Experience" },
] as const;

export type FeedbackCategory = (typeof FEEDBACK_CATEGORIES)[number]["value"];

export type FeedbackFields = {
  rating: number | null;
  category: FeedbackCategory;
  message: string;
};

export type FeedbackRow = {
  id: string;
  user_id: string;
  rating: number | null;
  category: FeedbackCategory;
  message: string;
  created_at: string;
  author_name?: string;
};

export const blankFeedback: FeedbackFields = {
  rating: null,
  category: "general",
  message: "",
};

export const MIN_MESSAGE = 5;
export const MAX_MESSAGE = 2000;

/** An empty string means the form is ready to send. */
export function feedbackProblem(fields: FeedbackFields): string {
  const message = fields.message.trim();
  if (message.length < MIN_MESSAGE) return "Write a little more so we know what you mean.";
  if (message.length > MAX_MESSAGE) return "That note is too long. Keep it under 2,000 characters.";
  if (fields.rating !== null && (fields.rating < 1 || fields.rating > 5)) return "Pick a score from 1 to 5, or leave it blank.";
  if (!FEEDBACK_CATEGORIES.some((item) => item.value === fields.category)) return "Pick a category from the list.";
  return "";
}

export function categoryLabel(value: string): string {
  return FEEDBACK_CATEGORIES.find((item) => item.value === value)?.label ?? "General";
}

export function friendlyFeedbackError(message: string): string {
  try {
    const parsed = JSON.parse(message) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // not JSON: fall through
  }
  if (message.toLowerCase().includes("too many")) return "Too many notes just now. Try again later.";
  return "That did not go through. Please try again in a moment.";
}

export function canSeeCompanyFeedback(role: string): boolean {
  return role === "owner" || role === "platform_admin";
}
