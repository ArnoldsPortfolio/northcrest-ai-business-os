import { describe, expect, it } from "vitest";
import { MockAssistantAdapter } from "../adapters/mock-assistant-adapter";

describe("owner-confirmed actions", () => {
  it("proposes one card per ask and runs nothing until confirmed", async () => {
    const port = new MockAssistantAdapter();
    const thread = await port.createThread("text", "personal-assistant");
    const turn = await port.sendMessage(thread.id, "Add a contact, schedule a meeting, create a task, and email me the week");
    expect(turn.actions?.map((action) => action.kind)).toEqual(["add_contact", "create_meeting", "create_task", "send_email"]);
    expect(turn.actions?.every((action) => action.status === "proposed")).toBe(true);
  });

  it("confirms once, cancels once, and links the calendar entry", async () => {
    const port = new MockAssistantAdapter();
    const thread = await port.createThread("text", "personal-assistant");
    const turn = await port.sendMessage(thread.id, "Schedule a meeting and create a task");
    const [meeting, task] = turn.actions ?? [];
    const done = await port.confirmAction(meeting.id);
    expect(done.status).toBe("done");
    expect(done.href).toBe("/dispatch");
    expect((await port.confirmAction(meeting.id)).status).toBe("done");
    expect((await port.cancelAction(task.id)).status).toBe("cancelled");
    expect((await port.confirmAction(task.id)).status).toBe("cancelled");
  });

  it("proposes nothing for a plain question", async () => {
    const port = new MockAssistantAdapter();
    const thread = await port.createThread("text", "personal-assistant");
    expect((await port.sendMessage(thread.id, "What should I look at today?")).actions).toEqual([]);
  });
});
