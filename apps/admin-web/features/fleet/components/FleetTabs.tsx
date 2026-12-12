"use client";

import { Card } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { SECTOR_COLORS } from "@/features/shared/sectors";
import type { FleetUpdate } from "../types";
import { groupBySector } from "../view-models";
import { UpdateList } from "./UpdateList";

export function FleetTabs({ updates, limit = 6 }: { updates: FleetUpdate[]; limit?: number }) {
  const groups = groupBySector(updates);
  return (
    <Card className="flex flex-col gap-3">
      <h2 className="text-sm font-semibold">Fleet updates</h2>
      <Tabs defaultValue={groups[0].sector}>
        <TabsList aria-label="Sector">
          {groups.map((group) => (
            <TabsTrigger key={group.sector} value={group.sector} className="flex items-center gap-1.5">
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ background: group.needsAttention ? "#fbbf24" : SECTOR_COLORS[group.sector] }}
                aria-hidden
              />
              {group.sector}
            </TabsTrigger>
          ))}
        </TabsList>
        {groups.map((group) => (
          <TabsContent key={group.sector} value={group.sector} className="mt-3">
            <UpdateList updates={group.updates.slice(0, limit)} empty={`${group.sector} agents have not reported yet.`} />
          </TabsContent>
        ))}
      </Tabs>
    </Card>
  );
}
