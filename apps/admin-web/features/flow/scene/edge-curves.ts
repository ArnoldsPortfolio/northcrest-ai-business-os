import { CubicBezierCurve3, Vector3 } from "three";
import { type Vec2, edgeControls, edgePorts } from "../layout";
import type { FlowGraph } from "../types";

export type EdgeCurve = { id: string; source: string; target: string; curve: CubicBezierCurve3; points: Vector3[]; seed: number };

const toVec = (point: Vec2) => new Vector3(point.x, 0, point.z);

/** Curves live in stage space, so they follow the stage lift and flatten with the cards. */
export function buildEdgeCurves(graph: FlowGraph): EdgeCurve[] {
  const byId = new Map(graph.nodes.map((node) => [node.id, node]));
  const curves: EdgeCurve[] = [];
  graph.edges.forEach((edge, index) => {
    const source = byId.get(edge.source);
    const target = byId.get(edge.target);
    if (!source || !target) return;
    const { from, to } = edgePorts(source, target);
    const [c1, c2] = edgeControls(from, to);
    const curve = new CubicBezierCurve3(toVec(from), toVec(c1), toVec(c2), toVec(to));
    curves.push({ id: edge.id, source: edge.source, target: edge.target, curve, points: curve.getPoints(48), seed: (index * 0.37) % 1 });
  });
  return curves;
}
