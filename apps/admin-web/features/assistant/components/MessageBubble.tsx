import { cn } from "@/lib/utils";
import { FileText, Film } from "lucide-react";
import { sizeLabel } from "../chat/attachments";
import { RichText } from "../chat/rich-text";
import { formatMoneyCell, splitBody } from "../message-table";
import type { AssistantMessage, ChatFile } from "../types";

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

/** Photos show as pictures, videos play, documents are links. Files open in a new tab. */
export function AttachmentList({ files }: { files: ChatFile[] }) {
  return (
    <ul aria-label="Attached files" className="mb-2 flex flex-wrap gap-2">
      {files.map((file) => (
        <li key={file.id} className="max-w-full">
          {file.kind === "image" ? (
            <a href={file.url} target="_blank" rel="noreferrer" className="block">
              <img src={file.url} alt={file.name} className="max-h-48 max-w-full rounded-xl object-cover" />
            </a>
          ) : file.kind === "video" ? (
            <video src={file.url} controls preload="metadata" aria-label={file.name} className="max-h-56 max-w-full rounded-xl">
              <track kind="captions" />
            </video>
          ) : (
            <a
              href={file.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-ink/20 px-3 py-1.5 text-sm text-ink hover:bg-ink/5"
            >
              {file.contentType.startsWith("video/") ? <Film size={16} aria-hidden /> : <FileText size={16} aria-hidden />}
              <span className="max-w-[14rem] truncate">{file.name}</span>
              <span className="text-xs text-muted">{sizeLabel(file.size)}</span>
            </a>
          )}
        </li>
      ))}
    </ul>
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
        {message.attachments && message.attachments.length > 0 ? <AttachmentList files={message.attachments} /> : null}
        <MessageBody body={message.body} />
      </div>
    </div>
  );
}
