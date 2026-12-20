import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { MessageBubble } from "../components/MessageBubble";
import { formatMoneyCell, splitBody, spokenText } from "../message-table";

const reply =
  "Here is today.\n\n| Metric | Value | Status |\n| --- | --- | --- |\n| Open leads | 2 | Up |\n| Quotes waiting | 1 | Review |\n\nQuotes need you.";

describe("metrics tables", () => {
  it("splits a reply into text and a real table", () => {
    const parts = splitBody(reply);
    expect(parts.map((part) => part.kind)).toEqual(["text", "table", "text"]);
    expect(parts[1]).toEqual({
      kind: "table",
      header: ["Metric", "Value", "Status"],
      rows: [
        ["Open leads", "2", "Up"],
        ["Quotes waiting", "1", "Review"],
      ],
    });
  });

  it("leaves a plain reply and a lone pipe line as text", () => {
    expect(splitBody("Open leads: 2.")).toEqual([{ kind: "text", text: "Open leads: 2." }]);
    expect(splitBody("a | b")).toEqual([{ kind: "text", text: "a | b" }]);
  });

  it("renders the bubble with a table and reads rows aloud as sentences", () => {
    const html = renderToStaticMarkup(
      createElement(MessageBubble, { message: { id: "m1", role: "assistant", modality: "text", body: reply, model: null } }),
    );
    expect(html).toContain("<table");
    expect(html).toContain("Open leads");
    expect(html).not.toContain("| ---");
    expect(spokenText(reply)).toBe("Here is today. Open leads: 2, Up. Quotes waiting: 1, Review. Quotes need you.");
  });

  it("formats a bare money zero as $0", () => {
    expect(formatMoneyCell("Value", "Revenue", "0")).toBe("$0");
    expect(formatMoneyCell("Value", "Open leads", "2")).toBe("2");
    expect(formatMoneyCell("Value", "Open Leads", "0")).toBe("0");
    expect(formatMoneyCell("Value", "Open Invoices", "0")).toBe("0");
    expect(formatMoneyCell("Value", "Ad spend", "40")).toBe("$40");
  });
});
