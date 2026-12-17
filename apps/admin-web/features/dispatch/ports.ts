import type { BoardQuery, DispatchBoard, GoalInput, GoalItem, MeetingInput, MeetingItem, TabSettings, TaskInput, TaskItem } from "./types";

export interface DispatchPort {
  loadBoard(query: BoardQuery): Promise<DispatchBoard>;
  loadTabs(): Promise<TabSettings>;
  saveTabs(tabs: TabSettings): Promise<TabSettings>;
  createMeeting(input: MeetingInput): Promise<MeetingItem>;
  updateMeeting(id: string, input: MeetingInput): Promise<MeetingItem>;
  createGoal(input: GoalInput): Promise<GoalItem>;
  updateGoal(id: string, input: GoalInput): Promise<GoalItem>;
  completeTask(id: string): Promise<void>;
  deleteMeeting(id: string): Promise<void>;
  deleteGoal(id: string): Promise<void>;
  createTask(input: TaskInput): Promise<TaskItem>;
  updateTask(id: string, input: TaskInput): Promise<TaskItem>;
  deleteTask(id: string): Promise<void>;
  moveJob(id: string, startsAt: string, endsAt: string): Promise<void>;
  cancelJob(id: string): Promise<void>;
}
