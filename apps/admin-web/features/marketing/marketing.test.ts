import { describe, expect, it } from "vitest";
import { navForRole } from "../shell/nav";
import { type CampaignDto, type MarketingDto, SAMPLE_MARKETING, campaignLine, canSend, peopleCount, sendLabel } from "./marketing";

const draft: CampaignDto = { id: "c", name: "n", subject: "s", body: "b", status: "draft", sent_count: 0, failed_count: 0 };
const ready: MarketingDto = { ...SAMPLE_MARKETING, email_ready: true, mailing_address: "1 Main St", subscribed: 5 };

describe("marketing helpers", () => {
  it("counts people lines", () => {
    expect(peopleCount("a@x.com\nnot\nb@x.com, Bo\n")).toBe(2);
    expect(peopleCount("")).toBe(0);
  });
  it("explains what blocks a send, in order", () => {
    expect(canSend(draft, SAMPLE_MARKETING)).toMatch(/not set up/);
    expect(canSend(draft, { ...ready, mailing_address: " " })).toMatch(/mailing address/);
    expect(canSend(draft, { ...ready, subscribed: 0 })).toMatch(/No one/);
    expect(canSend(draft, ready)).toBe("");
    expect(canSend({ ...draft, status: "sent" }, ready)).toMatch(/Already/);
  });
  it("words a campaign and its button", () => {
    expect(campaignLine(draft)).toMatch(/Draft/);
    expect(campaignLine({ ...draft, status: "sent", sent_count: 40, failed_count: 2 })).toBe("Sent to 40, 2 failed");
    expect(campaignLine({ ...draft, status: "sending", sent_count: 100 })).toMatch(/More people/);
    expect(sendLabel({ ...draft, status: "sending" })).toBe("Send next batch");
  });
  it("shows Marketing to the owner, dispatcher and platform admin, not to technicians", () => {
    const has = (role: string) => navForRole(role).work.some((item) => item.href === "/marketing");
    expect(has("owner")).toBe(true);
    expect(has("dispatcher")).toBe(true);
    expect(has("platform_admin")).toBe(true);
    expect(has("technician")).toBe(false);
  });
});
