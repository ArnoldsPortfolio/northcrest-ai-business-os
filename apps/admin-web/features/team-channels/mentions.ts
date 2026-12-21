import type { MentionChoice } from "./types";

const GROUPS: MentionChoice[] = [
  { token: "sales", label: "Sales" },
  { token: "dispatch", label: "Dispatch" },
  { token: "field", label: "Field" },
  { token: "billing", label: "Billing" },
];

/** The @query at the end of the draft, or null when the cursor is not in a mention. */
export function activeMention(draft: string): string | null {
  const match = /@([A-Za-z0-9._-]*)$/.exec(draft);
  if (!match) return null;
  const at = draft.length - match[0].length;
  if (at > 0 && !/\s/.test(draft[at - 1] ?? "")) return null;
  return match[1];
}

export function mentionChoices(query: string, people: { handle: string; fullName: string }[]): MentionChoice[] {
  const needle = query.toLowerCase();
  const named = people.map((person) => ({ token: person.handle, label: person.fullName }));
  return [...GROUPS, ...named].filter((item) => item.token.includes(needle) || item.label.toLowerCase().includes(needle)).slice(0, 8);
}

export function insertMention(draft: string, token: string): string {
  return draft.replace(/@([A-Za-z0-9._-]*)$/, `@${token} `);
}
