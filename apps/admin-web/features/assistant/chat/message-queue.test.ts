import { describe, expect, it } from "vitest";
import { QUEUE_LIMIT, dequeue, enqueue, takeNext } from "./message-queue";

describe("message queue", () => {
  it("keeps messages in order and ignores blanks", () => {
    let queue = enqueue([], " first ", "a");
    queue = enqueue(queue, "   ", "b");
    queue = enqueue(queue, "second", "c");
    expect(queue).toEqual([
      { id: "a", text: "first" },
      { id: "c", text: "second" },
    ]);
  });

  it("stops accepting past the limit", () => {
    let queue: ReturnType<typeof enqueue> = [];
    for (let i = 0; i < QUEUE_LIMIT + 2; i += 1) queue = enqueue(queue, `m${i}`, `id${i}`);
    expect(queue).toHaveLength(QUEUE_LIMIT);
  });

  it("removes one message by id", () => {
    expect(
      dequeue(
        [
          { id: "a", text: "x" },
          { id: "b", text: "y" },
        ],
        "a",
      ),
    ).toEqual([{ id: "b", text: "y" }]);
  });

  it("sends the next one only when idle and not paused", () => {
    const queue = [
      { id: "a", text: "x" },
      { id: "b", text: "y" },
    ];
    expect(takeNext(queue, true, false)).toBeNull();
    expect(takeNext(queue, false, true)).toBeNull();
    expect(takeNext([], false, false)).toBeNull();
    expect(takeNext(queue, false, false)).toEqual({ next: queue[0], rest: [queue[1]] });
  });
});
