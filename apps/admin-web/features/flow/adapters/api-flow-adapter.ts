import { mapActivity } from "@/features/shared/dashboard-mappers";
import type { DashboardSource } from "@/features/shared/dashboard-source";
import { api } from "@/lib/api";
import { buildCatalogGraph } from "../catalog";
import type { FlowGraphPort } from "../ports";
import { activityForNode, pulsesFromActivity } from "../pulses";
import type { FlowGraph, LivePulse, NodeActivity } from "../types";

type StudioDto = { nodes: { id: string; detail: string }[]; edges: { source: string; target: string; label: string }[] };

/**
 * The catalog owns the frozen F1–F23 ids and the layout. GET /v1/studio overlays its descriptions and any
 * extra edges. Live pulses and recent runs come from the agent_activity rows in GET /v1/dashboard.
 */
export class ApiFlowAdapter implements FlowGraphPort {
  private graph: Promise<FlowGraph> | null = null;

  constructor(private readonly source: DashboardSource) {}

  getGraph(): Promise<FlowGraph> {
    if (!this.graph) {
      this.graph = this.loadGraph();
      this.graph.catch(() => {
        this.graph = null;
      });
    }
    return this.graph;
  }

  async getLivePulses(): Promise<LivePulse[]> {
    const [graph, data] = await Promise.all([this.getGraph(), this.source.load()]);
    return pulsesFromActivity(data.activity.map(mapActivity), graph);
  }

  async getNodeActivity(nodeId: string): Promise<NodeActivity> {
    const [graph, data] = await Promise.all([this.getGraph(), this.source.load()]);
    return activityForNode(nodeId, data.activity.map(mapActivity), graph);
  }

  private async loadGraph(): Promise<FlowGraph> {
    const studio = await api<StudioDto>("/v1/studio");
    return overlayStudio(buildCatalogGraph(), studio);
  }
}

export function overlayStudio(base: FlowGraph, studio: StudioDto): FlowGraph {
  const detail = new Map(studio.nodes.map((node) => [node.id, node.detail]));
  const known = new Set(base.nodes.map((node) => node.id));
  const seen = new Set(base.edges.map((edge) => edge.id));
  const extra = studio.edges
    .filter((edge) => known.has(edge.source) && known.has(edge.target) && !seen.has(`${edge.source}->${edge.target}`))
    .map((edge) => ({ id: `${edge.source}->${edge.target}`, source: edge.source, target: edge.target, label: edge.label }));
  return {
    nodes: base.nodes.map((node) => ({ ...node, description: detail.get(node.id) || node.description })),
    edges: [...base.edges, ...extra],
  };
}
