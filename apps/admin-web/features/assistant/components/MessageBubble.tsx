import { cn } from "@/lib/utils";
import { splitBody } from "../message-table";
import type { AssistantMessage } from "../types";

/** Plain text stays as written. A Markdown table becomes a real table. */
export function MessageBody({ body }: { body: string }) {
  return (
    <div className="space-y-2">
      {splitBody(body).map((part, index) =>
        part.kind === "text" ? (
          <p key={`t-${index}-${part.text.slice(0, 12)}`} className="whitespace-pre-wrap">
            {part.text}
          </p>
        ) : (
          <div key={`g-${index}-${part.header.join("|")}`} className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr>
                  {part.header.map((cell, column) => (
                    <th
                      key={`${column}-${cell}`}
                      scope="col"
                      className="border-b border-ink/20 px-2 py-1.5 text-xs font-semibold uppercase tracking-wide text-muted"
                    >
                      {cell}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {part.rows.map((row, rowIndex) => (
                  <tr key={`${rowIndex}-${row[0]}`} className="border-b border-ink/10 last:border-0">
                    {row.map((cell, column) =>
                      column === 0 ? (
                        <th key={`${column}-${cell}`} scope="row" className="px-2 py-1.5 font-medium">
                          {cell}
                        </th>
                      ) : (
                        <td key={`${column}-${cell}`} className="px-2 py-1.5">
                          {cell}
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ),
      )}
    </div>
  );
}

export function MessageBubble({ message }: { message: AssistantMessage }) {
  const mine = message.role === "owner";
  const wide = !mine && message.body.includes("|");
  return (
    <div className={cn("flex", mine ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "glass-tile rounded-3xl px-4 py-3 text-base leading-relaxed text-ink",
          wide ? "w-full max-w-full" : "max-w-[85%] md:max-w-[75%]",
          mine ? "bg-ink/20" : "bg-ink/10",
        )}
      >
        <MessageBody body={message.body} />
      </div>
    </div>
  );
}
