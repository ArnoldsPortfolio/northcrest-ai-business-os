import { describe, expect, it } from "vitest";
import { arrangeWorkflows } from "./pins";
import { canEditCanvas, frameClass, motionClass, visualFor } from "./status";

describe("canvas lock", () => {
  it("lets only the platform admin edit", () => {
    expect(canEditCanvas("platform_admin")).toBe(true);
    expect(canEditCanvas("owner")).toBe(false);
    expect(canEditCanvas("dispatcher")).toBe(false);
    expect(canEditCanvas("technician")).toBe(false);
  });
});

describe("run status", () => {
  it("maps stored statuses and stays idle without one", () => {
    expect(visualFor(undefined)).toBe("idle");
    expect(visualFor("running")).toBe("running");
    expect(visualFor("succeeded")).toBe("done");
    expect(visualFor("failed")).toBe("failed");
    expect(visualFor("dead_letter")).toBe("failed");
    expect(visualFor("waiting")).toBe("waiting");
  });

  it("gives the running, finished, and failed steps a visible frame", () => {
    expect(frameClass("running")).toContain("outline-white");
    expect(frameClass("done")).toContain("outline-emerald-300");
    expect(frameClass("failed")).toContain("outline-red-400");
    expect(frameClass("idle")).toBe("");
  });

  it("uses a static highlight when motion is reduced", () => {
    expect(motionClass("running", true)).toBe("step-running step-running-still");
    expect(motionClass("running", false)).toBe("step-running");
    expect(motionClass("done", true)).toBe("step-done");
  });
});

describe("pinned agents", () => {
  it("pins the three main agents first and does not repeat them", () => {
    const items = [
      { id: "w-other", name: "Lead capture and routing", status: "draft", revision: 1 },
      { id: "w-voice", name: "Voice Receptionist", status: "draft", revision: 1 },
    ];
    const arranged = arrangeWorkflows(items);
    expect(arranged.pinned.map((item) => item.title)).toEqual(["Voice Receptionist", "Personal Assistant Agent", "Sales Follow-up"]);
    expect(arranged.pinned[0]).toMatchObject({ available: true, workflow: { id: "w-voice" } });
    expect(arranged.pinned[1]).toMatchObject({ available: true, href: "/assistant", key: "personal-assistant" });
    expect(arranged.pinned[2]).toMatchObject({ available: false, key: "sales-lead-follow-up" });
    expect(arranged.rest.map((item) => item.id)).toEqual(["w-other"]);
  });
});
