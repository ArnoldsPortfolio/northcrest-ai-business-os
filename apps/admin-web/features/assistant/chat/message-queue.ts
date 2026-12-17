/** Messages typed while the agent is still answering. They wait, in order, and go out one at a time. */

export type QueuedMessage = { id: string; text: string };

export const QUEUE_LIMIT = 5;

export function enqueue(queue: QueuedMessage[], text: string, id: string): QueuedMessage[] {
  const cleaned = text.trim();
  if (!cleaned || queue.length >= QUEUE_LIMIT) return queue;
  return [...queue, { id, text: cleaned }];
}

export function dequeue(queue: QueuedMessage[], id: string): QueuedMessage[] {
  return queue.filter((item) => item.id !== id);
}

/** The next message to send, and what is left. Nothing goes out while paused or while the agent is busy. */
export function takeNext(queue: QueuedMessage[], busy: boolean, paused: boolean): { next: QueuedMessage; rest: QueuedMessage[] } | null {
  if (busy || paused || queue.length === 0) return null;
  return { next: queue[0], rest: queue.slice(1) };
}
