import { Card } from "@/components/ui/card";
import type { FleetUpdate } from "../types";
import { engineerUpdates } from "../view-models";
import { UpdateList } from "./UpdateList";

export function EngineerFeed({ updates, limit = 6 }: { updates: FleetUpdate[]; limit?: number }) {
  return (
    <Card className="flex flex-col gap-3">
      <div>
        <h2 className="text-sm font-semibold">Engineer updates</h2>
        <p className="text-xs text-muted">What people on your team changed or ran by hand.</p>
      </div>
      <UpdateList
        updates={engineerUpdates(updates).slice(0, limit)}
        empty="Engineer changes show up here when someone edits settings or runs a simulation."
      />
    </Card>
  );
}
