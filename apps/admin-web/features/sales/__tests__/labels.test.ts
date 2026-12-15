import { describe, expect, it } from "vitest";
import { sourceLabel, stageLabel } from "../labels";

describe("sales words", () => {
  it("uses plain stage names", () => {
    expect(stageLabel("new")).toBe("New");
    expect(stageLabel("contacted")).toBe("Talked to");
    expect(stageLabel("quoted")).toBe("Quote sent");
    expect(stageLabel("won")).toBe("Won");
    expect(stageLabel("lost")).toBe("Lost");
    expect(stageLabel("in_progress")).toBe("New");
    expect(stageLabel("qualified")).toBe("New");
  });

  it("does not show the stored source code", () => {
    expect(sourceLabel("web_form")).toBe("Web form");
    expect(sourceLabel("call")).toBe("Phone");
    expect(sourceLabel("web")).not.toBe("web");
  });
});
