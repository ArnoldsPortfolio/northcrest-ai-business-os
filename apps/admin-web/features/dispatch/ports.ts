import type { BoardQuery, DispatchBoard, GoalInput, GoalItem, MeetingInput, MeetingItem, TabSettings } from "./types";

export interface DispatchPort {
  loadBoard(query: BoardQuery): Promise<DispatchBoard>;
  loadTabs(): Promise<TabSettings>;
  saveTabs(tabs: TabSettings): Promise<TabSettings>;
  createMeeting(input: MeetingInput): Promise<MeetingItem>;
  updateMeeting(id: string, input: MeetingInput): Promise<MeetingItem>;
  createGoal(input: GoalInput): Promise<GoalItem>;
  updateGoal(id: string, input: GoalInput): Promise<GoalItem>;
  completeTask(id: string): Promise<void>;
}
