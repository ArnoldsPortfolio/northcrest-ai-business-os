import { dayKeyInZone, zonedInputToIso } from "../clock";
import { quarterOverlaps } from "../place";
import type { DispatchPort } from "../ports";
import { addDays, daysFor, parseCivil } from "../range";
import { DEFAULT_TABS } from "../tabs";
import type {
  BoardQuery,
  DispatchBoard,
  GoalInput,
  GoalItem,
  JobItem,
  MeetingInput,
  MeetingItem,
  TabSettings,
  TaskInput,
  TaskItem,
} from "../types";

const ZONE = "America/Los_Angeles";

/** Seeded Summit Peak board for the desk when no API is configured. */
export class MockDispatchAdapter implements DispatchPort {
  private tabs: TabSettings = { tabs: [...DEFAULT_TABS.tabs], defaultTab: DEFAULT_TABS.defaultTab };
  private meetings: MeetingItem[];
  private goals: GoalItem[];
  private tasks: TaskItem[] = [
    { id: "task-1", title: "Call Avery about the water heater quote", dueAt: null },
    { id: "task-2", title: "Send the Henderson invoice reminder", dueAt: null },
  ];
  private jobs: JobItem[] | null = null;
  private seq = 1;

  constructor(private readonly now: () => Date = () => new Date()) {
    const day = dayKeyInZone(this.now().toISOString(), ZONE);
    this.meetings = [
      {
        id: "meet-huddle",
        title: "Morning dispatch huddle",
        notes: "Walk the board before the first visit.",
        location: "Shop office",
        startsAt: zonedInputToIso(`${day}T08:00`, ZONE),
        endsAt: zonedInputToIso(`${day}T08:30`, ZONE),
        calendar: "team",
      },
      {
        id: "meet-dentist",
        title: "Dentist",
        notes: "",
        location: "",
        startsAt: zonedInputToIso(`${day}T12:00`, ZONE),
        endsAt: zonedInputToIso(`${day}T13:00`, ZONE),
        calendar: "personal",
      },
    ];
    const { year, month } = parseCivil(day);
    this.goals = [
      {
        id: "goal-callbacks",
        title: "Cut callback rate",
        detail: "Fewer return visits after an AC diagnostic.",
        year,
        quarter: Math.floor((month - 1) / 3) + 1,
        status: "on_track",
        progress: 40,
      },
    ];
  }

  async loadBoard(query: BoardQuery): Promise<DispatchBoard> {
    const days = daysFor(query.anchor, query.view);
    // The two sample visits are placed once, around the first day looked at, then they can be moved.
    this.jobs ??= [
      job("job-riley", query.anchor, 9, "AC not cooling", "Riley Brooks", "booked"),
      job("job-quinn", addDays(query.anchor, 1), 13, "Water heater look", "Quinn Alvarez", "booked"),
    ];
    const start = zonedInputToIso(`${days[0]}T00:00`, ZONE);
    const end = zonedInputToIso(`${addDays(days[days.length - 1], 1)}T00:00`, ZONE);
    return {
      timezone: ZONE,
      anchor: query.anchor,
      view: query.view,
      window: { start, end },
      tabs: { tabs: [...this.tabs.tabs], defaultTab: this.tabs.defaultTab },
      canManage: true,
      jobs: this.jobs.filter((row) => overlaps(row.startsAt, row.endsAt, start, end)),
      meetings: this.meetings.filter((meeting) => overlaps(meeting.startsAt, meeting.endsAt, start, end)),
      goals: this.goals.filter((goal) => quarterOverlaps(goal.year, goal.quarter, days[0], addDays(days[days.length - 1], 1))),
      tasks: [...this.tasks],
    };
  }

  async deleteMeeting(id: string): Promise<void> {
    this.meetings = this.meetings.filter((item) => item.id !== id);
  }

  async deleteGoal(id: string): Promise<void> {
    this.goals = this.goals.filter((item) => item.id !== id);
  }

  async createTask(input: TaskInput): Promise<TaskItem> {
    const task = { id: `task-${this.seq}`, title: input.title, dueAt: input.dueAt };
    this.seq += 1;
    this.tasks = [...this.tasks, task];
    return task;
  }

  async updateTask(id: string, input: TaskInput): Promise<TaskItem> {
    const task = { id, title: input.title, dueAt: input.dueAt };
    this.tasks = this.tasks.map((item) => (item.id === id ? task : item));
    return task;
  }

  async deleteTask(id: string): Promise<void> {
    this.tasks = this.tasks.filter((item) => item.id !== id);
  }

  async moveJob(id: string, startsAt: string, endsAt: string): Promise<void> {
    this.jobs = (this.jobs ?? []).map((item) => (item.id === id ? { ...item, startsAt, endsAt } : item));
  }

  async cancelJob(id: string): Promise<void> {
    this.jobs = (this.jobs ?? []).filter((item) => item.id !== id);
  }

  async completeTask(id: string): Promise<void> {
    this.tasks = this.tasks.filter((task) => task.id !== id);
  }

  async loadTabs(): Promise<TabSettings> {
    return { tabs: [...this.tabs.tabs], defaultTab: this.tabs.defaultTab };
  }

  async saveTabs(tabs: TabSettings): Promise<TabSettings> {
    if (tabs.tabs.length === 0) throw new Error("Choose at least one calendar tab");
    this.tabs = { tabs: [...tabs.tabs], defaultTab: tabs.defaultTab };
    return this.loadTabs();
  }

  async createMeeting(input: MeetingInput): Promise<MeetingItem> {
    const meeting: MeetingItem = { ...input, calendar: input.calendar ?? "team", id: `meet-${this.seq}` };
    this.seq += 1;
    this.meetings = [...this.meetings, meeting];
    return meeting;
  }

  async updateMeeting(id: string, input: MeetingInput): Promise<MeetingItem> {
    const before = this.meetings.find((item) => item.id === id);
    const meeting: MeetingItem = { ...input, calendar: input.calendar ?? before?.calendar ?? "team", id };
    this.meetings = this.meetings.map((item) => (item.id === id ? meeting : item));
    return meeting;
  }

  async createGoal(input: GoalInput): Promise<GoalItem> {
    const goal = { ...input, id: `goal-${this.seq}` };
    this.seq += 1;
    this.goals = [...this.goals, goal];
    return goal;
  }

  async updateGoal(id: string, input: GoalInput): Promise<GoalItem> {
    const goal = { ...input, id };
    this.goals = this.goals.map((item) => (item.id === id ? goal : item));
    return goal;
  }
}

function job(id: string, day: string, hour: number, title: string, technicianName: string, status: string): JobItem {
  const clock = String(hour).padStart(2, "0");
  const endClock = String(hour + 2).padStart(2, "0");
  return {
    id,
    title,
    startsAt: zonedInputToIso(`${day}T${clock}:00`, ZONE),
    endsAt: zonedInputToIso(`${day}T${endClock}:00`, ZONE),
    status,
    technicianName,
    jobId: id,
    jobStatus: "scheduled",
    priority: "standard",
  };
}

function overlaps(startIso: string, endIso: string, rangeStart: string, rangeEnd: string): boolean {
  return Date.parse(startIso) < Date.parse(rangeEnd) && Date.parse(endIso) > Date.parse(rangeStart);
}
