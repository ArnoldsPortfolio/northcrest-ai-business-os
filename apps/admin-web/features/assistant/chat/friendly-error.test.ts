import { describe, expect, it } from "vitest";
import { friendlyError } from "./friendly-error";

describe("friendly errors", () => {
  it("is calm and never technical", () => {
    expect(friendlyError("TypeError: Failed to fetch")).toContain("connection was interrupted");
    expect(friendlyError("The message was not sent.")).toContain("still here");
    expect(friendlyError("500 Internal Server Error at line 40")).toBe("Something interrupted the response. You can try again.");
  });
});
