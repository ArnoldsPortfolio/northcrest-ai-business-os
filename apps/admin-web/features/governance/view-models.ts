/** Owner-only governance desk. Dispatchers can read the product, not the policy set. */

export function canGovern(role: string): boolean {
  return role === "owner";
}

export type PolicyDocumentRow = {
  kind: string;
  title: string;
  agent_key: string;
  priority: number;
  body: string;
};

export type VerdictRow = {
  verdict: string;
  action_kind: string;
  reasons: string;
  agent_key: string;
};

export function documentsInPriority(documents: PolicyDocumentRow[]): PolicyDocumentRow[] {
  return [...documents].sort((left, right) => left.priority - right.priority || left.title.localeCompare(right.title));
}

export function verdictLines(verdicts: VerdictRow[]): string[] {
  return verdicts.map((row) => `${row.verdict} ${row.agent_key} ${row.action_kind}: ${row.reasons}`);
}
