import { cn } from "@/lib/utils";
import { RichText } from "../chat/rich-text";
import { formatMoneyCell, splitBody } from "../message-table";
import type { AssistantMessage } from "../types";

/** Plain text stays as written. A Markdown table becomes a real table. */
export function MessageBody({ body }: { body: string }) {
  return (
    <div className="space-y-2">
      {splitBody(body).map((part, index) =>
        part.kind === "text" ? (
          <RichText key={`t-${index}-${part.text.length}`} text={part.text} />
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
                    {row.map((cell, column) => {
                      const shown = formatMoneyCell(part.header[column] ?? "", row[0] ?? "", cell);
                      return column === 0 ? (
                        <th key={`${column}-${shown}`} scope="row" className="px-2 py-1.5 font-medium">
                          {shown}
                        </th>
                      ) : (
                        <td key={`${column}-${shown}`} className="px-2 py-1.5">
                          {shown}
                        </td>
                      );
                    })}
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
  if (!mine) {
    // Answers are plain text on the page, not a box, so long replies can breathe.
    return (
      <div className="chat-enter glass-bubble max-w-[46rem] rounded-[1.4rem] rounded-bl-md px-4 py-3 text-base text-ink">
        <MessageBody body={message.body} />
      </div>
    );
  }
  return (
    <div className="chat-enter flex justify-end">
      <div
        className={cn(
          "glass-bubble glass-bubble-mine rounded-[1.4rem] rounded-br-md px-4 py-3 text-base leading-relaxed text-ink",
          wide ? "w-full" : "max-w-[85%] md:max-w-[75%]",
        )}
      >
        <MessageBody body={message.body} />
      </div>
    </div>
  );
}
