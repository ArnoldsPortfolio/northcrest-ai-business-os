// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from "vitest";
import { POINTER_DROP, type PointerDropDetail, startPointerDrag } from "../pointer-drag";

function pointer(type: string, x: number, y: number): Event {
  const event = new Event(type, { bubbles: true, cancelable: true });
  Object.assign(event, { clientX: x, clientY: y, pointerType: "touch", button: 0 });
  return event;
}

afterEach(() => {
  document.body.innerHTML = "";
  vi.restoreAllMocks();
});

describe("touch drag", () => {
  it("hands the dragged entry to the column under the finger when it lets go", () => {
    const column = document.createElement("div");
    column.setAttribute("data-drop-day", "2026-12-28");
    document.body.appendChild(column);
    document.elementFromPoint = vi.fn(() => column);
    const dropped: PointerDropDetail[] = [];
    column.addEventListener(POINTER_DROP, (event) => dropped.push((event as CustomEvent<PointerDropDetail>).detail));

    startPointerDrag(
      { pointerType: "touch", button: 0, clientX: 10, clientY: 10 } as React.PointerEvent,
      { kind: "job", id: "job-1" },
      "Moving",
    );
    window.dispatchEvent(pointer("pointermove", 12, 12)); // too small: still a tap
    expect(column.hasAttribute("data-drop-over")).toBe(false);
    window.dispatchEvent(pointer("pointermove", 60, 120));
    expect(column.getAttribute("data-drop-over")).toBe("true");
    window.dispatchEvent(pointer("pointerup", 60, 120));

    expect(dropped).toEqual([{ ref: { kind: "job", id: "job-1" }, clientY: 120 }]);
    expect(column.hasAttribute("data-drop-over")).toBe(false);
  });

  it("does nothing for a tap, a mouse, or a cancelled gesture", () => {
    const column = document.createElement("div");
    column.setAttribute("data-drop-day", "2026-12-28");
    document.body.appendChild(column);
    document.elementFromPoint = vi.fn(() => column);
    const dropped: unknown[] = [];
    column.addEventListener(POINTER_DROP, (event) => dropped.push(event));

    startPointerDrag({ pointerType: "mouse", button: 0, clientX: 0, clientY: 0 } as React.PointerEvent, { kind: "job", id: "a" }, "Moving");
    window.dispatchEvent(pointer("pointermove", 90, 90));
    window.dispatchEvent(pointer("pointerup", 90, 90));
    startPointerDrag({ pointerType: "touch", button: 0, clientX: 0, clientY: 0 } as React.PointerEvent, { kind: "job", id: "b" }, "Moving");
    window.dispatchEvent(pointer("pointerup", 2, 2));
    startPointerDrag({ pointerType: "touch", button: 0, clientX: 0, clientY: 0 } as React.PointerEvent, { kind: "job", id: "c" }, "Moving");
    window.dispatchEvent(pointer("pointermove", 90, 90));
    window.dispatchEvent(pointer("pointercancel", 90, 90));
    expect(dropped).toEqual([]);
  });
});
