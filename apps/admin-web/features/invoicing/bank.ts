// Bank statement reading and matching for demo mode. It mirrors the rules in northcrest_invoicing/bank.py.
// A match is evidence that a line belongs to a record. It never marks an invoice paid.
import { daysBetween } from "./engine";
import type { BankKind } from "./types";

export const FAR_DAYS = 45;
export type ParsedLine = { postedOn: string; description: string; amount: number };
export type Pool = {
  kind: BankKind;
  id: string;
  sign: 1 | -1;
  cents: number;
  on: string | null;
  name: string;
  label: string;
  open: boolean;
};
export type Decision = { record: Pool | null; reason: string };

const DATE = /^(\d{4}-\d{2}-\d{2}|\d{1,2}\/\d{1,2}\/\d{4})$/;

export function parseAmount(raw: string): number | null {
  const text = raw.trim();
  if (!text) return null;
  const negative = (text.startsWith("(") && text.endsWith(")")) || text.startsWith("-") || text.endsWith("-");
  const digits = text.replace(/[\s$,()+-]/g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(digits)) return null;
  const value = Math.round(Number(digits) * 100) / 100;
  return negative ? -value : value;
}

export function parseDay(raw: string): string | null {
  const iso = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw);
  if (iso) return raw;
  const us = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(raw);
  return us ? `${us[3]}-${us[1].padStart(2, "0")}-${us[2].padStart(2, "0")}` : null;
}

function fields(line: string): string[] {
  const delimiter = line.includes("\t") ? "\t" : ",";
  const out: string[] = [];
  let current = "";
  let quoted = false;
  for (const char of line) {
    if (char === '"') quoted = !quoted;
    else if (char === delimiter && !quoted) {
      out.push(current.trim());
      current = "";
    } else current += char;
  }
  out.push(current.trim());
  return out;
}

function readLine(line: string): ParsedLine | string {
  const parts = fields(line);
  const day = parts.find((part) => DATE.test(part)) ?? "";
  const posted = day ? parseDay(day) : null;
  let at = -1;
  for (let i = parts.length - 1; i >= 0; i--) {
    if (parts[i] !== day && parseAmount(parts[i]) !== null) {
      at = i;
      break;
    }
  }
  if (!posted) return "No date found";
  if (at < 0) return "No amount found";
  const amount = parseAmount(parts[at]) ?? 0;
  if (amount === 0) return "The amount is zero";
  const words = parts.filter((part, i) => i !== at && part !== day && part);
  return { postedOn: posted, description: words.join(" ").slice(0, 200) || "(no description)", amount };
}

export function parseStatement(text: string): { lines: ParsedLine[]; skipped: { line: string; reason: string }[] } {
  const lines: ParsedLine[] = [];
  const skipped: { line: string; reason: string }[] = [];
  const rows = text
    .split("\n")
    .map((row) => row.trim())
    .filter(Boolean);
  rows.forEach((row, index) => {
    const read = readLine(row);
    if (typeof read === "string") {
      if (index === 0 && row.toLowerCase().includes("date")) return;
      skipped.push({ line: row.slice(0, 80), reason: read });
    } else lines.push(read);
  });
  return { lines, skipped };
}

const centsOf = (amount: number) => Math.round(Math.abs(amount) * 100);
const sameKey = (a: { kind: string | null; id: string | null }, b: { kind: string; id: string }) => a.kind === b.kind && a.id === b.id;

export function exactMatches(line: ParsedLine, pool: Pool[], taken: { kind: string | null; id: string | null }[]): Pool[] {
  const sign = line.amount > 0 ? 1 : -1;
  return pool.filter((r) => r.open && r.sign === sign && r.cents === centsOf(line.amount) && !taken.some((t) => sameKey(t, r)));
}

const namesIt = (description: string, name: string) =>
  name
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((word) => word.length >= 4)
    .some((word) => description.toLowerCase().includes(word));

export function decide(line: ParsedLine, pool: Pool[], taken: { kind: string | null; id: string | null }[]): Decision {
  const found = exactMatches(line, pool, taken);
  if (found.length === 0) return { record: null, reason: "No open record has exactly this amount." };
  if (found.length === 1) {
    const gap = found[0].on ? Math.abs(daysBetween(found[0].on, line.postedOn)) : null;
    if (gap !== null && gap > FAR_DAYS)
      return { record: null, reason: `One record has this amount, but its date is ${gap} days from this line.` };
    return { record: found[0], reason: "Exact amount, and the only open record with it." };
  }
  const named = found.filter((r) => namesIt(line.description, r.name));
  if (named.length === 1) return { record: named[0], reason: `Exact amount, and the description names ${named[0].name}.` };
  return { record: null, reason: `${found.length} records have this amount. Pick the right one.` };
}

export function options(line: ParsedLine, pool: Pool[], taken: { kind: string | null; id: string | null }[], limit = 8): Pool[] {
  const sign = line.amount > 0 ? 1 : -1;
  const cents = centsOf(line.amount);
  return pool
    .filter((r) => r.open && r.sign === sign && !taken.some((t) => sameKey(t, r)))
    .sort((a, b) => Math.abs(a.cents - cents) - Math.abs(b.cents - cents) || a.label.localeCompare(b.label))
    .slice(0, limit);
}
