import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { rangeLabel } from "../range";
import { TAB_LABEL } from "../tabs";
import type { CalendarTab, CalendarView } from "../types";

const VIEWS: CalendarView[] = ["day", "week", "month"];

export function CalendarChrome({
  anchor,
  view,
  tabs,
  tab,
  canManage,
  onView,
  onTab,
  onShift,
  onToday,
  onCreate,
}: {
  anchor: string;
  view: CalendarView;
  tabs: CalendarTab[];
  tab: CalendarTab;
  canManage: boolean;
  onView: (view: CalendarView) => void;
  onTab: (tab: CalendarTab) => void;
  onShift: (direction: -1 | 1) => void;
  onToday: () => void;
  onCreate: () => void;
}) {
  return (
    <div className="mb-4 flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-label="Previous"
            className="h-11 w-11 xl:h-9 xl:w-9"
            onClick={() => onShift(-1)}
          >
            <ChevronLeft size={16} />
          </Button>
          <Button type="button" variant="outline" size="sm" className="h-11 xl:h-8" onClick={onToday}>
            Today
          </Button>
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-label="Next"
            className="h-11 w-11 xl:h-9 xl:w-9"
            onClick={() => onShift(1)}
          >
            <ChevronRight size={16} />
          </Button>
        </div>
        <p className="text-sm font-medium sm:text-base">{rangeLabel(anchor, view)}</p>
        <div className="w-full sm:ml-auto sm:w-auto">
          <Tabs value={view} onValueChange={(value) => onView(value as CalendarView)}>
            <TabsList aria-label="Calendar view">
              {VIEWS.map((item) => (
                <TabsTrigger key={item} value={item} className="capitalize">
                  {item}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs value={tab} onValueChange={(value) => onTab(value as CalendarTab)}>
          <TabsList aria-label="Calendar tabs">
            {tabs.map((item) => (
              <TabsTrigger key={item} value={item}>
                {TAB_LABEL[item]}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        {canManage ? (
          <Button type="button" size="sm" onClick={onCreate}>
            {tab === "goals" ? "New goal" : tab === "personal" ? "New personal entry" : "New meeting"}
          </Button>
        ) : null}
      </div>
    </div>
  );
}
