"use client";

import { OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useMemo } from "react";

export type StudioNode = { id: string; label: string; kind: string; sector: string; detail: string };
export type StudioEdge = { source: string; target: string; label: string };

const sectorOrder = ["Marketing", "Sales", "Operations", "Finance", "Customer Service"];

export function layoutNodes(nodes: StudioNode[]) {
  const counts = new Map<string, number>();
  return nodes.map((node) => {
    const sector = sectorOrder.indexOf(node.sector);
    const index = counts.get(node.sector) || 0;
    counts.set(node.sector, index + 1);
    const column = Math.floor(index / 2);
    const row = index % 2;
    return {
      ...node,
      x: (sector - 2) * 4.2,
      y: row === 0 ? 0.8 : -0.8,
      z: column * -2.2,
    };
  });
}

export function FlowStage({
  nodes,
  edges,
  onSelect,
}: {
  nodes: StudioNode[];
  edges: StudioEdge[];
  onSelect: (id: string) => void;
}) {
  const placed = useMemo(() => layoutNodes(nodes), [nodes]);
  const byId = useMemo(() => new Map(placed.map((node) => [node.id, node])), [placed]);

  return (
    <Canvas camera={{ position: [0, 6, 14], fov: 42 }}>
      <color attach="background" args={["#14120e"]} />
      <ambientLight intensity={0.7} />
      <directionalLight position={[8, 12, 6]} intensity={1.3} />
      <OrbitControls enablePan enableZoom />
      {placed.map((node) => (
        // biome-ignore lint/a11y/useKeyWithClickEvents: keyboard selection is the button list beside the canvas
        <mesh key={node.id} position={[node.x, node.y, node.z]} onClick={() => onSelect(node.id)}>
          <boxGeometry args={node.kind === "agent" ? [1.5, 0.7, 0.7] : [1.3, 0.55, 0.55]} />
          <meshStandardMaterial color={node.kind === "data" ? "#1e4a3a" : node.kind === "agent" ? "#c4622d" : "#f4efe6"} />
        </mesh>
      ))}
      {edges.map((edge) => {
        const from = byId.get(edge.source);
        const to = byId.get(edge.target);
        if (!from || !to) return null;
        return <Line key={`${edge.source}-${edge.target}`} from={from} to={to} />;
      })}
    </Canvas>
  );
}

function Line({
  from,
  to,
}: {
  from: { x: number; y: number; z: number };
  to: { x: number; y: number; z: number };
}) {
  const points = useMemo(
    () => [
      [from.x, from.y, from.z],
      [to.x, to.y, to.z],
    ],
    [from, to],
  );
  return (
    <line>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[new Float32Array(points.flat()), 3]} />
      </bufferGeometry>
      <lineBasicMaterial color="#e08b5a" />
    </line>
  );
}
