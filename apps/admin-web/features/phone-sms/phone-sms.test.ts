import { describe, expect, it } from "vitest";
import { NUMBER_CHOICES, TRACKER_LABEL, choiceById, trackerIndex } from "./types";

describe("phone and SMS onboarding copy", () => {
  it("shows local 10DLC and toll-free trade-offs", () => {
    expect(NUMBER_CHOICES.map((item) => item.id)).toEqual(["local", "toll_free"]);
    expect(choiceById("local").timing).toContain("A2P 10DLC");
    expect(choiceById("local").timing).toContain("3–10 business days");
    expect(choiceById("toll_free").timing).toContain("fastest start");
    expect(choiceById("toll_free").title).toBe("Toll-free number");
  });

  it("tracks Draft through Approved", () => {
    expect(TRACKER_LABEL.draft).toBe("Draft");
    expect(TRACKER_LABEL.number_provisioned).toBe("Number provisioned");
    expect(TRACKER_LABEL.submitted).toBe("Submitted");
    expect(TRACKER_LABEL.approved).toBe("Approved");
    expect(trackerIndex("not_started")).toBe(-1);
    expect(trackerIndex("submitted")).toBe(2);
    expect(trackerIndex("in_review")).toBe(2);
    expect(trackerIndex("approved")).toBe(3);
  });
});
