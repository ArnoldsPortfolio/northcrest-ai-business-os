import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { RichText, parseBlocks } from "./rich-text";

describe("rich text", () => {
  it("reads headings, lists, code and paragraphs", () => {
    const blocks = parseBlocks("## Plan\n\nFirst line\nsecond line\n\n- one\n- two\n\n1. a\n2. b\n\n```ts\nconst x = 1;\n```");
    expect(blocks.map((block) => block.kind)).toEqual(["h", "p", "ul", "ol", "code"]);
    expect(blocks[2]).toMatchObject({ items: ["one", "two"] });
    expect(blocks[4]).toMatchObject({ lang: "ts", code: "const x = 1;" });
  });

  it("keeps a half-streamed code fence as code instead of breaking", () => {
    const blocks = parseBlocks("Here:\n```js\nlet a =");
    expect(blocks.map((block) => block.kind)).toEqual(["p", "code"]);
  });

  it("leaves an unclosed marker as plain text", () => {
    const html = renderToStaticMarkup(<RichText text="Total is **6800 so far" />);
    expect(html).toContain("**6800 so far");
    expect(html).not.toContain("<strong>");
  });

  it("renders bold, inline code and safe links only", () => {
    const html = renderToStaticMarkup(
      <RichText text={"**Bold** and `code` and [site](https://example.com) and [bad](javascript:alert(1))"} />,
    );
    expect(html).toContain("<strong>Bold</strong>");
    expect(html).toContain("<code");
    expect(html).toContain('href="https://example.com"');
    expect(html).not.toContain('href="javascript');
  });

  it("never injects raw HTML", () => {
    const html = renderToStaticMarkup(<RichText text="<img src=x onerror=alert(1)>" />);
    expect(html).toContain("&lt;img");
    expect(html).not.toContain("<img");
  });
});
