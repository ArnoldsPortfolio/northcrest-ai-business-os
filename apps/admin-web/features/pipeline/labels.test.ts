import { describe, expect, it } from "vitest";
import { pipelineColumn } from "./labels";

describe("pipeline columns", () => {
  it("shows a sentence instead of the stored value", () => {
    expect(pipelineColumn("in_progress")).toBe("In progress");
    expect(pipelineColumn("scheduled")).toBe("Scheduled");
    expect(pipelineColumn("lost")).toBe("Lost");
    expect(pipelineColumn("en_route")).toBe("On the way");
    expect(pipelineColumn("completed")).toBe("Finished");
  });
});
