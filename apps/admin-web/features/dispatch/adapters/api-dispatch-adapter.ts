import { api } from "@/lib/api";
import type { DispatchPort } from "../ports";
import { parseTabs } from "../tabs";
import type {
  BoardQuery,
  CalendarView,
  DispatchBoard,
  GoalInput,
  GoalItem,
  GoalStatus,
  JobItem,
  MeetingInput,
  MeetingItem,
  TabSettings,
  TaskInput,
  TaskItem,
} from "../types";

type RequestFn = <T>(path: string, init?: RequestInit) => Promise<T>;

type TabsDto = { tabs: string[]; default_tab: string };

type JobDto = {
  id: string;
  title: string;
  starts_at: string;
  ends_at: string;
  status: string;
  technician_name: string;
  job_id: string | null;
  job_status: string | null;
  priority: string | null;
};

type MeetingDto = {
  id: string;
  title: string;
  notes: string;
  location: string;
  starts_at: string;
  ends_at: string;
  calendar?: string;
  category?: string;
};

type GoalDto = {
  id: string;
  title: string;
  detail: string;
  year: number;
  quarter: number;
  status: string;
  progress: number;
};

type BoardDto = {
  timezone: string;
  anchor: string;
  view: CalendarView;
  window: { start: string; end: string };
  tabs: TabsDto;
  can_manage: boolean;
  jobs: JobDto[];
  meetings: MeetingDto[];
  goals: GoalDto[];
  tasks?: { id: string; title: string; due_at: string | null }[];
};

export class ApiDispatchAdapter implements DispatchPort {
  constructor(private readonly request: RequestFn = api) {}

  async loadBoard(query: BoardQuery): Promise<DispatchBoard> {
    const params = new URLSearchParams({ anchor: query.anchor, view: query.view });
    return mapBoard(await this.request<BoardDto>(`v1/dispatch/calendar?${params}`));
  }

  async loadTabs(): Promise<TabSettings> {
    return mapTabs(await this.request<TabsDto>("v1/dispatch/tabs"));
  }

  async saveTabs(tabs: TabSettings): Promise<TabSettings> {
    const body = await this.request<TabsDto>("v1/dispatch/tabs", {
      method: "PUT",
      body: JSON.stringify({ tabs: tabs.tabs, default_tab: tabs.defaultTab }),
    });
    return mapTabs(body);
  }

  async createMeeting(input: MeetingInput): Promise<MeetingItem> {
    return mapMeeting(await this.request<MeetingDto>("v1/dispatch/meetings", { method: "POST", body: meetingBody(input) }));
  }

  async updateMeeting(id: string, input: MeetingInput): Promise<MeetingItem> {
    return mapMeeting(await this.request<MeetingDto>(`v1/dispatch/meetings/${id}`, { method: "PATCH", body: meetingBody(input) }));
  }

  async createGoal(input: GoalInput): Promise<GoalItem> {
    return mapGoal(await this.request<GoalDto>("v1/dispatch/goals", { method: "POST", body: goalBody(input) }));
  }

  async completeTask(id: string): Promise<void> {
    await this.request<unknown>(`v1/dispatch/tasks/${id}/done`, { method: "POST" });
  }

  async deleteMeeting(id: string): Promise<void> {
    await this.request<unknown>(`v1/dispatch/meetings/${id}`, { method: "DELETE" });
  }

  async deleteGoal(id: string): Promise<void> {
    await this.request<unknown>(`v1/dispatch/goals/${id}`, { method: "DELETE" });
  }

  async createTask(input: TaskInput): Promise<TaskItem> {
    const row = await this.request<{ id: string; title: string; due_at: string | null }>("v1/dispatch/tasks", {
      method: "POST",
      body: JSON.stringify({ title: input.title, due_at: input.dueAt ?? "" }),
    });
    return { id: row.id, title: row.title, dueAt: row.due_at };
  }

  async updateTask(id: string, input: TaskInput): Promise<TaskItem> {
    const row = await this.request<{ id: string; title: string; due_at: string | null }>(`v1/dispatch/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ title: input.title, due_at: input.dueAt ?? "" }),
    });
    return { id: row.id, title: row.title, dueAt: row.due_at };
  }

  async deleteTask(id: string): Promise<void> {
    await this.request<unknown>(`v1/dispatch/tasks/${id}`, { method: "DELETE" });
  }

  async moveJob(id: string, startsAt: string, endsAt: string): Promise<void> {
    await this.request<unknown>(`v1/dispatch/jobs/${id}/move`, {
      method: "POST",
      body: JSON.stringify({ starts_at: startsAt, ends_at: endsAt }),
    });
  }

  async cancelJob(id: string): Promise<void> {
    await this.request<unknown>(`v1/dispatch/jobs/${id}/cancel`, { method: "POST" });
  }

  async updateGoal(id: string, input: GoalInput): Promise<GoalItem> {
    return mapGoal(await this.request<GoalDto>(`v1/dispatch/goals/${id}`, { method: "PATCH", body: goalBody(input) }));
  }
}

function mapBoard(body: BoardDto): DispatchBoard {
  return {
    timezone: body.timezone,
    anchor: body.anchor,
    view: body.view,
    window: body.window,
    tabs: mapTabs(body.tabs),
    canManage: body.can_manage,
    jobs: body.jobs.map(mapJob),
    meetings: body.meetings.map(mapMeeting),
    goals: body.goals.map(mapGoal),
    tasks: (body.tasks ?? []).map((task) => ({ id: task.id, title: task.title, dueAt: task.due_at })),
  };
}

function mapTabs(body: TabsDto): TabSettings {
  return parseTabs(body.tabs, body.default_tab);
}

function mapJob(body: JobDto): JobItem {
  return {
    id: body.id,
    title: body.title,
    startsAt: body.starts_at,
    endsAt: body.ends_at,
    status: body.status,
    technicianName: body.technician_name,
    jobId: body.job_id,
    jobStatus: body.job_status,
    priority: body.priority,
  };
}

function mapMeeting(body: MeetingDto): MeetingItem {
  return {
    id: body.id,
    title: body.title,
    notes: body.notes,
    location: body.location,
    startsAt: body.starts_at,
    endsAt: body.ends_at,
    calendar: body.calendar === "personal" ? "personal" : "team",
    category: body.category ?? "",
  };
}

function mapGoal(body: GoalDto): GoalItem {
  return {
    id: body.id,
    title: body.title,
    detail: body.detail,
    year: body.year,
    quarter: body.quarter,
    status: goalStatus(body.status),
    progress: body.progress,
  };
}

function goalStatus(value: string): GoalStatus {
  if (value === "on_track" || value === "at_risk" || value === "done" || value === "planned") return value;
  return "planned";
}

function meetingBody(input: MeetingInput): string {
  return JSON.stringify({
    title: input.title,
    notes: input.notes,
    location: input.location,
    starts_at: input.startsAt,
    ends_at: input.endsAt,
    calendar: input.calendar,
    category: input.category,
  });
}

function goalBody(input: GoalInput): string {
  return JSON.stringify({
    title: input.title,
    detail: input.detail,
    year: input.year,
    quarter: input.quarter,
    status: input.status,
    progress: input.progress,
  });
}
