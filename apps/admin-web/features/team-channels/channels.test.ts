import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ChannelSwitcher } from "./ChannelSwitcher";
import { SmsFallbackList } from "./SmsFallbackList";
import { TeamThreadCard } from "./TeamThreadCard";
import { explain } from "./api";
import { activeMention, insertMention, mentionChoices } from "./mentions";
import type { TeamChannel, TeamMessage, TeamPerson } from "./types";

const channels: TeamChannel[] = [
  { id: "c-sales", slug: "sales", name: "Sales", kind: "department" },
  { id: "c-dispatch", slug: "dispatch", name: "Dispatch", kind: "department" },
  { id: "c-field", slug: "field", name: "Field", kind: "department" },
  { id: "c-billing", slug: "billing", name: "Billing", kind: "department" },
];

const riley: TeamPerson = {
  id: "u-tech",
  full_name: "Riley Brooks",
  handle: "riley.brooks",
  role: "technician",
  department: "field",
  phone: "17025550188",
  sms_fallback_enabled: true,
};

const messages: TeamMessage[] = [
  {
    id: "m1",
    author_user_id: "u-owner",
    author_name: "Jordan Hale",
    body: "@riley.brooks the condenser is loud",
    mentioned_user_ids: ["u-tech"],
    source: "desk",
    sms: [],
    created_at: "2026-06-15T18:00:00Z",
  },
  {
    id: "m2",
    author_user_id: "u-tech",
    author_name: "Riley Brooks",
    body: "On my way",
    mentioned_user_ids: [],
    source: "sms",
    sms: [],
    created_at: "2026-06-15T18:05:00Z",
  },
];

describe("department channels and job threads", () => {
  it("switches the four department channels and badges a text reply", () => {
    const html = renderToStaticMarkup(createElement(ChannelSwitcher, { channels, selectedId: "c-field", onSelect: () => undefined }));
    expect(html).toContain("#sales");
    expect(html).toContain("#dispatch");
    expect(html).toContain("#field");
    expect(html).toContain("#billing");
    expect(html).toContain('aria-pressed="true"');

    const thread = renderToStaticMarkup(
      createElement(TeamThreadCard, {
        title: "Team thread · AC not cooling",
        hint: "Mention Sales, Dispatch, Billing, or a field tech.",
        messages,
        draft: "@field ",
        people: [{ handle: riley.handle, fullName: riley.full_name }],
        notice: "",
        onDraft: () => undefined,
        onSend: () => undefined,
      }),
    );
    expect(thread).toContain("Team thread · AC not cooling");
    expect(thread).toContain("via SMS");
    expect(thread).toContain("On my way");
    expect(thread).toContain("@field");
  });

  it("suggests departments and teammates, and shows the text fallback control", () => {
    expect(activeMention("check @fie")).toBe("fie");
    expect(activeMention("email me@desk")).toBeNull();
    expect(mentionChoices("fie", [{ handle: "riley.brooks", fullName: "Riley Brooks" }]).map((item) => item.token)).toEqual(["field"]);
    expect(mentionChoices("riley", [{ handle: "riley.brooks", fullName: "Riley Brooks" }])[0]?.token).toBe("riley.brooks");
    expect(insertMention("ask @ri", "riley.brooks")).toBe("ask @riley.brooks ");

    const fallback = renderToStaticMarkup(createElement(SmsFallbackList, { people: [riley], canEdit: true, onSave: () => undefined }));
    expect(fallback).toContain("Text fallback");
    expect(fallback).toContain("Riley Brooks");
    expect(fallback).toContain("17025550188");
    expect(explain(new Error('{"detail":"Only an owner can add a channel."}'))).toBe("Only an owner can add a channel.");
  });
});
