export type BodyPart = { kind: "text"; text: string } | { kind: "table"; header: string[]; rows: string[][] };

const SEPARATOR = /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$/;

function isRow(line: string): boolean {
  return line.trim().startsWith("|") && line.includes("|", line.indexOf("|") + 1);
}

function cells(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

/** Splits a reply into plain text and Markdown tables. Anything that is not a well-formed table stays text. */
export function splitBody(body: string): BodyPart[] {
  const lines = body.split("\n");
  const parts: BodyPart[] = [];
  let text: string[] = [];
  const flush = () => {
    const joined = text.join("\n").trim();
    if (joined) parts.push({ kind: "text", text: joined });
    text = [];
  };
  let i = 0;
  while (i < lines.length) {
    const next = lines[i + 1];
    if (isRow(lines[i]) && next !== undefined && SEPARATOR.test(next.trim())) {
      const header = cells(lines[i]);
      let end = i + 2;
      const rows: string[][] = [];
      while (end < lines.length && isRow(lines[end])) {
        const row = cells(lines[end]);
        rows.push(header.map((_, index) => row[index] ?? ""));
        end += 1;
      }
      flush();
      parts.push({ kind: "table", header, rows });
      i = end;
      continue;
    }
    text.push(lines[i]);
    i += 1;
  }
  flush();
  return parts;
}

const MONEY_HEADER = /revenue|amount|total|balance|price|goal|owed|sales|cost|spend|expense|mrr|ad spend/i;
const COUNT_METRIC = /\b(leads?|invoices?|tasks?|jobs?|callbacks?|appointments?|inventory|quotes?|customers?|reviews?|count|open)\b/i;
const BARE_NUMBER = /^-?\d+(?:\.\d+)?$/;

/** Bare money figures become dollars. Integer counts stay plain numbers. */
export function formatMoneyCell(header: string, metric: string, cell: string): string {
  if (!BARE_NUMBER.test(cell)) return cell;
  if (COUNT_METRIC.test(metric) && !MONEY_HEADER.test(metric)) return cell;
  const headerIsValue = /^value$/i.test(header.trim());
  const money = headerIsValue ? MONEY_HEADER.test(metric) : MONEY_HEADER.test(header) || MONEY_HEADER.test(metric);
  if (!money) return cell;
  const value = Number(cell);
  if (!Number.isFinite(value)) return cell;
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: value % 1 === 0 ? 0 : 2 }).format(
    value,
  );
}

/** A table read aloud becomes one sentence per row, not a run of pipe symbols. */
export function spokenText(body: string): string {
  return splitBody(body)
    .map((part) => {
      if (part.kind === "text") return part.text;
      return part.rows.map((row) => (row.length > 1 ? `${row[0]}: ${row.slice(1).filter(Boolean).join(", ")}.` : `${row[0]}.`)).join(" ");
    })
    .join(" ");
}
