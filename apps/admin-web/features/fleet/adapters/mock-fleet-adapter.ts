import { mockSessionState } from "@/features/session/adapters/mock-session-adapter";
import { SeededRandom, hashString } from "@/features/shared/prng";
import type { Sector } from "@/features/shared/sectors";
import type { FleetFeedPort } from "../ports";
import type { FleetUpdate } from "../types";

type Line = [sector: Sector, kind: "agent" | "engineer", actor: string, summary: string, status: FleetUpdate["status"]];

const LINES: Line[] = [
  ["Marketing", "agent", "Intake", "Stored a new lead and queued the first reply", "ok"],
  ["Marketing", "engineer", "Casey Nguyen", "Simulated a web lead through the inbox", "ok"],
  ["Marketing", "agent", "Intake", "Merged a duplicate lead and re-scored it", "ok"],
  ["Sales", "agent", "Quoting", "Held a quote for owner review. Total came from the catalog", "attention"],
  ["Sales", "engineer", "Jordan Hale", "Updated the approval threshold in settings", "ok"],
  ["Sales", "agent", "Qualification", "Scored a lead at tier A and alerted the closer", "ok"],
  ["Operations", "agent", "Scheduling", "Held a slot for Riley Brooks", "ok"],
  ["Operations", "agent", "Escalation", "Opened a priority 1 task for a safety keyword", "attention"],
  ["Operations", "engineer", "Morgan Ellis", "Added a technician skill to the roster", "ok"],
  ["Finance", "agent", "Payments", "Payment link timed out three times and went to the dead-letter queue", "error"],
  ["Finance", "engineer", "Priya Raman", "Reconciled the books preview for last week", "ok"],
  ["Finance", "agent", "Manager summary", "Wrote the nightly ten-line digest", "ok"],
  ["Customer Service", "agent", "Follow-up", "Deferred an SMS that landed inside quiet hours", "ok"],
  ["Customer Service", "engineer", "Riley Brooks", "Marked a job en route", "ok"],
  ["Customer Service", "agent", "Reviews", "Kept a 3-star rating private and alerted the owner", "attention"],
  ["Customer Service", "agent", "Voice receptionist", "Handed a caller to a person with a context summary", "ok"],
];

export class MockFleetAdapter implements FleetFeedPort {
  constructor(private readonly now: () => number = Date.now) {}

  async getUpdates(): Promise<FleetUpdate[]> {
    const random = new SeededRandom(hashString(`${mockSessionState.activeTenantId}:fleet`));
    let at = this.now() - 2 * 60_000;
    return LINES.map(([sector, actorKind, actorName, summary, status], index) => {
      at -= random.int(4, 25) * 60_000;
      return { id: `mock-${index}`, sector, actorKind, actorName, summary, status, createdAt: new Date(at).toISOString() };
    });
  }
}
