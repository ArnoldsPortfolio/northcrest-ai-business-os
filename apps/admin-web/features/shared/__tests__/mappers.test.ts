import { describe, expect, it } from "vitest";
import { toActivityStatus } from "../activity";
import { mapActivity } from "../dashboard-mappers";
import { SeededRandom } from "../prng";
import { relativeTime } from "../time";

describe("shared helpers", () => {
  it("normalizes activity status", () => {
    expect(toActivityStatus("ok")).toBe("ok");
    expect(toActivityStatus("attention")).toBe("attention");
    expect(toActivityStatus("failed")).toBe("error");
    expect(toActivityStatus("???")).toBe("attention");
  });

  it("maps unknown sectors to Operations and non-engineers to agents", () => {
    const row = mapActivity({ id: "1", sector: "Weird", actor_kind: "bot", actor_name: "X", summary: "s", status: "ok", created_at: "t" });
    expect(row.sector).toBe("Operations");
    expect(row.actorKind).toBe("agent");
  });

  it("formats relative time", () => {
    const now = Date.parse("2026-06-10T12:00:00Z");
    expect(relativeTime("2026-06-10T11:59:50Z", now)).toBe("just now");
    expect(relativeTime("2026-06-10T11:30:00Z", now)).toBe("30m ago");
    expect(relativeTime("2026-06-10T07:00:00Z", now)).toBe("5h ago");
    expect(relativeTime("garbage", now)).toBe("unknown");
  });

  it("seeds reproducibly", () => {
    expect(new SeededRandom(7).next()).toBe(new SeededRandom(7).next());
  });
});
