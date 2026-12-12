"use client";

import { EmptyState, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { SECTORS, SECTOR_COLORS } from "@/features/shared/sectors";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState } from "react";
import { graphBounds } from "../layout";
import type { PulseStore } from "../pulse-store";
import { StudioCamera } from "../studio-camera";
import type { FlowGraph } from "../types";
import { useLivePulses } from "../use-live-pulses";
import { NodePanel } from "./NodePanel";
import { StudioToolbar } from "./StudioToolbar";
import { useStudioInput } from "./use-studio-input";

const FlowCanvas = dynamic(() => import("../scene/FlowCanvas"), {
  ssr: false,
  loading: () => <Skeleton className="h-full w-full rounded-3xl" />,
});

export function FlowStudio({ initialNode }: { initialNode: string | null }) {
  const { flow } = usePorts();
  const graph = useResource(() => flow.getGraph(), "graph");
  const { store, paused } = useLivePulses(flow);

  if (graph.status === "loading") return <Skeleton className="h-[calc(100vh-9rem)] min-h-[480px] rounded-3xl" />;
  if (graph.status === "error") return <ErrorState what="Flow Studio" onRetry={graph.reload} />;
  if (graph.data.nodes.length === 0)
    return <EmptyState title="No flows to show" hint="The flow catalog is empty. Check the studio endpoint." />;
  return <StudioStage graph={graph.data} store={store} paused={paused} initialNode={initialNode} />;
}

type StageProps = { graph: FlowGraph; store: PulseStore; paused: boolean; initialNode: string | null };

function StudioStage({ graph, store, paused, initialNode }: StageProps) {
  const camera = useMemo(() => new StudioCamera(graphBounds(graph.nodes)), [graph]);
  const [selectedId, setSelectedId] = useState<string | null>(graph.nodes.some((node) => node.id === initialNode) ? initialNode : null);
  const surface = useRef<HTMLDivElement>(null);
  useStudioInput(surface, camera);
  const [active, setActive] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setActive(store.activeCount()), 1000);
    return () => clearInterval(timer);
  }, [store]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="display text-2xl">Flow Studio</h1>
          <p className="text-xs text-muted">Frozen flows F1–F23 and the agents that run them. Glow follows real backend activity.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={paused ? "warn" : "good"}>{paused ? "Live feed paused" : `Live · ${active} active`}</Badge>
          {SECTORS.map((sector) => (
            <span key={sector} className="flex items-center gap-1.5 text-xs text-muted">
              <span className="h-2 w-2 rounded-full" style={{ background: SECTOR_COLORS[sector] }} /> {sector}
            </span>
          ))}
        </div>
      </div>
      <div
        ref={surface}
        // biome-ignore lint/a11y/noNoninteractiveTabindex: the surface takes keyboard pan and zoom
        tabIndex={0}
        role="application"
        aria-label="Flow map. Arrow keys pan, plus and minus zoom, F fits, R resets, 2 and 3 switch views."
        className="relative h-[calc(100vh-9rem)] min-h-[480px] touch-none overflow-hidden rounded-3xl border border-line bg-[radial-gradient(900px_500px_at_50%_0%,rgba(79,70,229,0.16),transparent_65%),#050813] outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
      >
        <FlowCanvas graph={graph} camera={camera} store={store} selectedId={selectedId} onSelect={setSelectedId} />
        <div className="pointer-events-none absolute inset-x-0 bottom-3 z-20 flex justify-center px-3">
          <div className="pointer-events-auto">
            <StudioToolbar camera={camera} />
          </div>
        </div>
        {selectedId ? (
          <NodePanel graph={graph} nodeId={selectedId} store={store} onClose={() => setSelectedId(null)} onSelect={setSelectedId} />
        ) : null}
      </div>
    </div>
  );
}
