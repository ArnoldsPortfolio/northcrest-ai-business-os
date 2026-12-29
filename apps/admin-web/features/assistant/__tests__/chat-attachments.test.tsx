import { act } from "react";
// @vitest-environment happy-dom
import { createRoot } from "react-dom/client";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { MockAssistantAdapter } from "../adapters/mock-assistant-adapter";
import { MessageComposer } from "../chat/MessageComposer";
import { MAX_FILES, defaultText, kindOf, refusal, sizeLabel } from "../chat/attachments";
import type { PendingFile } from "../chat/attachments";
import { MessageBubble } from "../components/MessageBubble";
import { useAssistantThread } from "../hooks/use-assistant-thread";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const base = {
  draft: "",
  sending: false,
  phase: "off" as const,
  onDraft: () => undefined,
  onSend: () => undefined,
  onStop: () => undefined,
  onListen: () => undefined,
};

const ready: PendingFile = {
  key: "a",
  name: "quote.pdf",
  size: 2048,
  kind: "document",
  status: "ready",
  file: { id: "f1", name: "quote.pdf", kind: "document", contentType: "application/pdf", size: 2048, url: "/f1" },
};

describe("attachment rules", () => {
  it("sorts files by type and refuses the ones that cannot work, in plain words", () => {
    expect(kindOf({ type: "image/png", name: "a.png" })).toBe("image");
    expect(kindOf({ type: "video/mp4", name: "a.mp4" })).toBe("video");
    expect(kindOf({ type: "application/pdf", name: "a.pdf" })).toBe("document");
    expect(refusal({ type: "image/png", name: "a.png", size: 100 }, 0)).toBe("");
    expect(refusal({ type: "image/png", name: "a.png", size: 11 * 1024 * 1024 }, 0)).toBe("Photos can be 10 MB or smaller.");
    expect(refusal({ type: "video/mp4", name: "a.mp4", size: 26 * 1024 * 1024 }, 0)).toBe("Videos can be 25 MB or smaller.");
    expect(refusal({ type: "image/png", name: "a.png", size: 100 }, MAX_FILES)).toBe("Attach up to 5 files at a time.");
    expect(refusal({ type: "image/png", name: "a.png", size: 0 }, 0)).toBe("That file is empty.");
    expect(sizeLabel(2048)).toBe("2 KB");
    expect(sizeLabel(3 * 1024 * 1024)).toBe("3.0 MB");
    expect(defaultText(["a.pdf", "b.png"])).toBe("Attached a.pdf, b.png");
    expect(defaultText([])).toBe("");
  });
});

describe("the + button", () => {
  it("is offered with a name, and files wait beside the box with a Send button", () => {
    const html = renderToStaticMarkup(
      <MessageComposer {...base} files={[ready]} onAddFiles={() => undefined} onRemoveFile={() => undefined} />,
    );
    expect(html).toContain('aria-label="Add photos, videos or documents"');
    expect(html).toContain("quote.pdf");
    expect(html).toContain('aria-label="Remove quote.pdf"');
    expect(html).toContain('aria-label="Send"');
    expect(renderToStaticMarkup(<MessageComposer {...base} />)).not.toContain("Add photos, videos or documents");
  });

  it("hands picked files up, and a remove tap removes one", async () => {
    const picked = vi.fn();
    const removed = vi.fn();
    const host = document.createElement("div");
    document.body.append(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(<MessageComposer {...base} files={[ready]} onAddFiles={picked} onRemoveFile={removed} />);
    });
    const input = host.querySelector("input[data-attach-input]") as HTMLInputElement;
    const file = new File(["x"], "roof.png", { type: "image/png" });
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    await act(async () => {
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    expect(picked).toHaveBeenCalledWith([file]);
    await act(async () => {
      (host.querySelector('button[aria-label="Remove quote.pdf"]') as HTMLButtonElement).click();
    });
    expect(removed).toHaveBeenCalledWith("a");
    await act(async () => root.unmount());
  });

  it("will not send while a file is still uploading, and says so", () => {
    const uploading: PendingFile = { ...ready, key: "b", status: "uploading", file: undefined };
    const html = renderToStaticMarkup(<MessageComposer {...base} draft="hi" files={[uploading]} onAddFiles={() => undefined} />);
    expect(html).toContain("Adding…");
    expect(html).not.toContain('aria-label="Send"');
  });

  it("shows why a file was refused", () => {
    const failed: PendingFile = { ...ready, key: "c", status: "failed", file: undefined, error: "Photos can be 10 MB or smaller." };
    expect(renderToStaticMarkup(<MessageComposer {...base} files={[failed]} onAddFiles={() => undefined} />)).toContain(
      "Photos can be 10 MB or smaller.",
    );
  });
});

describe("files in the chat", () => {
  it("shows photos, videos and documents on the sent line", () => {
    const html = renderToStaticMarkup(
      <MessageBubble
        message={{
          id: "m1",
          role: "owner",
          modality: "text",
          body: "Attached roof.png, tour.mp4, quote.pdf",
          model: null,
          attachments: [
            { id: "1", name: "roof.png", kind: "image", contentType: "image/png", size: 10, url: "/1" },
            { id: "2", name: "tour.mp4", kind: "video", contentType: "video/mp4", size: 10, url: "/2" },
            { id: "3", name: "quote.pdf", kind: "document", contentType: "application/pdf", size: 4096, url: "/3" },
          ],
        }}
      />,
    );
    expect(html).toContain('<img src="/1" alt="roof.png"');
    expect(html).toContain("<video");
    expect(html).toContain('href="/3"');
    expect(html).toContain("4 KB");
  });
});

function Probe({ port, out }: { port: MockAssistantAdapter; out: { current: ReturnType<typeof useAssistantThread> | null } }) {
  out.current = useAssistantThread(port, true);
  return null;
}

describe("sending with files", () => {
  it("uploads on pick, sends the file ids with the message, and clears the tray", async () => {
    const port = new MockAssistantAdapter();
    const stream = vi.spyOn(port, "streamMessage");
    const out: { current: ReturnType<typeof useAssistantThread> | null } = { current: null };
    const host = document.createElement("div");
    const root = createRoot(host);
    await act(async () => {
      root.render(<Probe port={port} out={out} />);
    });
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    URL.createObjectURL = () => "blob:demo";
    await act(async () => {
      await out.current?.addFiles([new File(["abc"], "quote.pdf", { type: "application/pdf" })]);
    });
    expect(out.current?.files.map((item) => item.status)).toEqual(["ready"]);
    await act(async () => {
      await out.current?.addFiles([
        new File(["x"], "huge.mp4", { type: "video/mp4" }),
        new File([new Uint8Array(1)], "a.png", { type: "image/png" }),
      ]);
    });
    expect(out.current?.files).toHaveLength(3);
    out.current?.removeFile(out.current.files[1].key);
    await act(async () => {
      await out.current?.send();
    });
    const options = stream.mock.calls[0][5];
    expect(options?.attachmentIds).toHaveLength(2);
    expect(stream.mock.calls[0][1]).toBe("Attached quote.pdf, a.png");
    const owner = [...(out.current?.detail?.messages ?? [])].reverse().find((message) => message.role === "owner");
    expect(owner?.attachments?.map((item) => item.name)).toEqual(["quote.pdf", "a.png"]);
    expect(out.current?.files).toEqual([]);
    await act(async () => root.unmount());
  });
});
