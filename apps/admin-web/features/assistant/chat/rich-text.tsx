import type { ReactNode } from "react";

/** A small, safe Markdown renderer for chat replies. It builds React elements, never raw HTML.
 *  Half-written Markdown while a reply streams (an open ``` fence, a lone **) never breaks the page. */

export type Block =
  | { kind: "p"; text: string }
  | { kind: "h"; level: 1 | 2 | 3; text: string }
  | { kind: "ul" | "ol"; items: string[] }
  | { kind: "code"; lang: string; code: string };

const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBER = /^\s*\d+[.)]\s+(.*)$/;
const HEADING = /^(#{1,3})\s+(.*)$/;

export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  let paragraph: string[] = [];
  const flush = () => {
    if (paragraph.length > 0) blocks.push({ kind: "p", text: paragraph.join("\n") });
    paragraph = [];
  };
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    const fence = line.match(/^\s*```(\w*)\s*$/);
    if (fence) {
      flush();
      const code: string[] = [];
      index += 1;
      while (index < lines.length && !/^\s*```\s*$/.test(lines[index])) {
        code.push(lines[index]);
        index += 1;
      }
      blocks.push({ kind: "code", lang: fence[1], code: code.join("\n") });
      continue;
    }
    const heading = line.match(HEADING);
    if (heading) {
      flush();
      blocks.push({ kind: "h", level: heading[1].length as 1 | 2 | 3, text: heading[2] });
      continue;
    }
    const bullet = line.match(BULLET);
    const number = bullet ? null : line.match(NUMBER);
    if (bullet || number) {
      flush();
      const kind = bullet ? "ul" : "ol";
      const last = blocks[blocks.length - 1];
      const item = (bullet ?? number)?.[1] ?? "";
      if (last && last.kind === kind) last.items.push(item);
      else blocks.push({ kind, items: [item] });
      continue;
    }
    if (line.trim() === "") flush();
    else paragraph.push(line);
  }
  flush();
  return blocks;
}

const INLINE = /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\*[^*\s][^*\n]*\*)|(\[[^\]\n]+\]\((?:https?:\/\/|mailto:)[^)\s]+\))/g;

export function renderInline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let key = 0;
  for (const match of text.matchAll(INLINE)) {
    const at = match.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const token = match[0];
    key += 1;
    if (match[1]) {
      out.push(
        <code key={key} className="rounded bg-ink/10 px-1 py-0.5 font-mono text-[0.9em]">
          {token.slice(1, -1)}
        </code>,
      );
    } else if (match[2]) {
      out.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    } else if (match[3]) {
      out.push(<em key={key}>{token.slice(1, -1)}</em>);
    } else {
      const parts = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      out.push(
        <a key={key} href={parts?.[2]} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
          {parts?.[1]}
        </a>,
      );
    }
    last = at + token.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function RichText({ text }: { text: string }) {
  const blocks = parseBlocks(text);
  return (
    <div className="space-y-2.5 leading-relaxed">
      {blocks.map((block, index) => {
        const key = `${block.kind}-${index}`;
        if (block.kind === "code") {
          return (
            <figure key={key} className="overflow-hidden rounded-xl border border-ink/10 bg-ink/5">
              {block.lang ? <figcaption className="border-b border-ink/10 px-3 py-1 text-xs text-muted">{block.lang}</figcaption> : null}
              <pre className="overflow-x-auto p-3 font-mono text-sm leading-snug">
                <code>{block.code}</code>
              </pre>
            </figure>
          );
        }
        if (block.kind === "h") {
          return (
            <p key={key} className="pt-1 text-base font-semibold">
              {renderInline(block.text)}
            </p>
          );
        }
        if (block.kind === "ul" || block.kind === "ol") {
          const List = block.kind === "ul" ? "ul" : "ol";
          return (
            <List key={key} className={`space-y-1 pl-5 ${block.kind === "ul" ? "list-disc" : "list-decimal"}`}>
              {block.items.map((item, at) => (
                <li key={`${key}-${at}-${item.slice(0, 8)}`}>{renderInline(item)}</li>
              ))}
            </List>
          );
        }
        return (
          <p key={key} className="whitespace-pre-wrap">
            {renderInline((block as Extract<Block, { kind: "p" }>).text)}
          </p>
        );
      })}
    </div>
  );
}
