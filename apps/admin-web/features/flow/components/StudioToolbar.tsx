"use client";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { Maximize2, MousePointer2, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { useSyncExternalStore } from "react";
import type { StudioCamera } from "../studio-camera";

function Segment({ pressed, onClick, children }: { pressed: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors duration-200",
        pressed ? "bg-copper text-white" : "text-muted hover:text-ink",
      )}
    >
      {children}
    </button>
  );
}

export function StudioToolbar({ camera }: { camera: StudioCamera }) {
  const view = useSyncExternalStore(camera.subscribe, camera.getSnapshot, camera.getSnapshot);

  return (
    <div
      role="toolbar"
      aria-label="Flow Studio view controls"
      className="glass flex flex-wrap items-center gap-2 rounded-2xl px-2 py-1.5 shadow-xl"
    >
      <div className="flex rounded-2xl bg-white/[0.04] p-0.5">
        <Segment pressed={view.mode === "2d"} onClick={() => camera.setMode("2d")}>
          2D
        </Segment>
        <Segment pressed={view.mode === "3d"} onClick={() => camera.setMode("3d")}>
          3D
        </Segment>
      </div>
      <button
        type="button"
        aria-pressed={view.cursorTilt}
        onClick={() => camera.setCursorTilt(!view.cursorTilt)}
        title="Move the cursor up and down to tilt between 3D and flat"
        className={cn(
          "flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs font-medium transition-colors duration-200",
          view.cursorTilt ? "bg-teal/15 text-teal" : "text-muted hover:text-ink",
        )}
      >
        <MousePointer2 size={13} aria-hidden /> Cursor tilt
      </button>
      <label className="flex items-center gap-2 text-xs text-muted">
        Tilt
        <input
          type="range"
          min={0}
          max={100}
          value={view.tiltPercent}
          aria-label="Camera tilt, 0 is flat and 100 is isometric"
          onChange={(event) => camera.setManualTilt(Number(event.target.value) / 100)}
          className="h-1 w-24 accent-indigo-400"
        />
      </label>
      <div className="flex items-center gap-0.5">
        <Button variant="ghost" size="icon" className="h-8 w-8" aria-label="Zoom out" onClick={() => camera.zoomBy(1 / 1.25)}>
          <ZoomOut size={15} />
        </Button>
        <output aria-label="Zoom level" className="w-12 text-center text-xs font-semibold tabular-nums">
          {view.zoomPercent}%
        </output>
        <Button variant="ghost" size="icon" className="h-8 w-8" aria-label="Zoom in" onClick={() => camera.zoomBy(1.25)}>
          <ZoomIn size={15} />
        </Button>
      </div>
      <Button variant="ghost" size="sm" onClick={() => camera.fit()} aria-label="Fit to view">
        <Maximize2 size={14} /> Fit
      </Button>
      <Button variant="ghost" size="sm" onClick={() => camera.reset()} aria-label="Reset view">
        <RotateCcw size={14} /> Reset
      </Button>
    </div>
  );
}
