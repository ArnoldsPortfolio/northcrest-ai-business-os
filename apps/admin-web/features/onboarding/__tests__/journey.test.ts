import { canvasNodeForFocus } from "@/features/workflows/canvas-focus";
import { describe, expect, it } from "vitest";
import { SetupJourney, choiceReady, profileReady, selectedOffer } from "../journey";
import { plainFailure } from "../plain-failure";
import { SAMPLE_OFFERS } from "../sample";

describe("setup journey", () => {
  it("walks forward and back without skipping a step", () => {
    const welcome = new SetupJourney();
    const business = welcome.forward();
    const choice = business.forward();
    const preview = choice.forward();
    const done = preview.forward();
    expect(welcome.current()).toBe("welcome");
    expect(business.current()).toBe("business");
    expect(choice.current()).toBe("choice");
    expect(preview.current()).toBe("preview");
    expect(done.current()).toBe("done");
    expect(done.forward().current()).toBe("done");
    expect(welcome.back().current()).toBe("welcome");
    expect(preview.back().current()).toBe("choice");
  });

  it("asks for a name, a city, and one job before continuing", () => {
    expect(profileReady({ businessName: "", city: "Las Vegas", trade: "landscaping" })).toMatch(/name/);
    expect(profileReady({ businessName: "Silver Mesa Landscapes", city: " ", trade: "turf" })).toMatch(/city/);
    expect(profileReady({ businessName: "Silver Mesa Landscapes", city: "Las Vegas", trade: "" })).toMatch(/does/);
    expect(profileReady({ businessName: "Silver Mesa Landscapes", city: "Las Vegas", trade: "pavers" })).toBe("");
    expect(choiceReady("", SAMPLE_OFFERS)).toMatch(/first/);
    expect(choiceReady("leads", SAMPLE_OFFERS)).toBe("");
    expect(selectedOffer("leads", SAMPLE_OFFERS)?.title).toBe("Answer and follow up with new leads");
  });

  it("opens the lead path on the board and hides a bad answer", () => {
    expect(canvasNodeForFocus("leads")).toBe("F1");
    expect(canvasNodeForFocus("visits")).toBe("F5");
    expect(canvasNodeForFocus("unknown")).toBe("F1");
    expect(plainFailure(new Error('{"detail":"Add the city you work in."}'))).toBe("Add the city you work in.");
    expect(plainFailure(new Error('{"detail":"Unknown node F1"}'))).toBe("We couldn't save that. Try again in a moment.");
  });
});
