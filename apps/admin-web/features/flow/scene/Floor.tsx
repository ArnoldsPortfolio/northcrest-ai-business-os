"use client";

import { SECTORS, SECTOR_COLORS } from "@/features/shared/sectors";
import { Grid, Html } from "@react-three/drei";
import { useMemo } from "react";
import { LANE_ROWS } from "../catalog";
import { ROW_H, boundsCenter, graphBounds } from "../layout";
import { useScene } from "./scene-context";

const LANES = [
  { label: "Agents", row: LANE_ROWS.agents - 0.24, height: 1.95, color: "#a5b4fc" },
  ...SECTORS.map((sector) => ({ label: sector, row: LANE_ROWS[sector], height: ROW_H * 0.92, color: SECTOR_COLORS[sector] })),
];

/** Lane labels end just left of the first column of cards. */
const LABEL_X = -1.25;

/** The glowing grid, the sector lane tints, and the lane labels. */
export function Floor() {
  const { graph } = useScene();
  const bounds = useMemo(() => graphBounds(graph.nodes, { x: 2.2, z: 1.6, left: 1.9 }), [graph]);
  const center = boundsCenter(bounds);
  const width = bounds.maxX - bounds.minX;
  const depth = bounds.maxZ - bounds.minZ;

  return (
    <group>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[center.x, -0.03, center.z]}>
        <planeGeometry args={[width, depth]} />
        <meshBasicMaterial color="#070b19" />
      </mesh>
      <Grid
        position={[center.x, -0.01, center.z]}
        args={[width, depth]}
        cellSize={0.55}
        cellThickness={0.6}
        cellColor="#18205a"
        sectionSize={3.3}
        sectionThickness={0.7}
        sectionColor="#222d80"
        fadeDistance={900}
        fadeStrength={0}
        infiniteGrid={false}
      />
      {LANES.map((lane) => (
        <group key={lane.label} position={[center.x, 0.004, lane.row * ROW_H]}>
          <mesh rotation={[-Math.PI / 2, 0, 0]}>
            <planeGeometry args={[width - 0.4, lane.height]} />
            <meshBasicMaterial color={lane.color} transparent opacity={0.055} depthWrite={false} />
          </mesh>
          <Html position={[LABEL_X - center.x, 0, 0]} style={{ pointerEvents: "none" }} zIndexRange={[5, 0]}>
            <span
              className="block -translate-x-full whitespace-nowrap text-[10px] font-semibold uppercase tracking-[0.18em]"
              style={{ color: lane.color, opacity: 0.85 }}
            >
              {lane.label}
            </span>
          </Html>
        </group>
      ))}
    </group>
  );
}
