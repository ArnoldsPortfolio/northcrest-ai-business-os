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

/** A table read aloud becomes one sentence per row, not a run of pipe symbols. */
export function spokenText(body: string): string {
  return splitBody(body)
    .map((part) => {
      if (part.kind === "text") return part.text;
      return part.rows.map((row) => (row.length > 1 ? `${row[0]}: ${row.slice(1).filter(Boolean).join(", ")}.` : `${row[0]}.`)).join(" ");
    })
    .join(" ");
}
