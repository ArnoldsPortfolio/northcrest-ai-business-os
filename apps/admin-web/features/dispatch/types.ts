export type CalendarView = "day" | "week" | "month";

export type CalendarTab = "jobs" | "meetings" | "goals" | "personal" | "all";

export type MeetingCalendar = "team" | "personal";

export type TabSettings = {
  tabs: CalendarTab[];
  defaultTab: CalendarTab;
};

export type JobItem = {
  id: string;
  title: string;
  startsAt: string;
  endsAt: string;
  status: string;
  technicianName: string;
  jobId: string | null;
  jobStatus: string | null;
  priority: string | null;
};

export type MeetingItem = {
  id: string;
  title: string;
  notes: string;
  location: string;
  startsAt: string;
  endsAt: string;
  calendar: MeetingCalendar;
  category?: string;
};

export type GoalStatus = "planned" | "on_track" | "at_risk" | "done";

export type GoalItem = {
  id: string;
  title: string;
  detail: string;
  year: number;
  quarter: number;
  status: GoalStatus;
  progress: number;
};

export type MeetingInput = {
  title: string;
  notes: string;
  location: string;
  startsAt: string;
  endsAt: string;
  calendar?: MeetingCalendar;
  category?: string;
};

export type GoalInput = {
  title: string;
  detail: string;
  year: number;
  quarter: number;
  status: GoalStatus;
  progress: number;
};

export type TaskItem = { id: string; title: string; dueAt: string | null };
export type TaskInput = { title: string; dueAt: string | null };

export type DispatchBoard = {
  timezone: string;
  anchor: string;
  view: CalendarView;
  window: { start: string; end: string };
  tabs: TabSettings;
  canManage: boolean;
  jobs: JobItem[];
  meetings: MeetingItem[];
  goals: GoalItem[];
  tasks: TaskItem[];
};

export type BoardQuery = {
  anchor: string;
  view: CalendarView;
};
