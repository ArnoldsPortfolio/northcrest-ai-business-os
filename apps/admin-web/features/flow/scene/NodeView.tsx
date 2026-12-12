"use client";

import { SECTOR_COLORS } from "@/features/shared/sectors";
import { Html, RoundedBox } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { Mesh, MeshStandardMaterial } from "three";
import { NOMINAL_PX_PER_UNIT, nodeSize, worldPosition } from "../layout";
import type { FlowNode } from "../types";
import { NodeCard } from "./NodeCard";
import { useScene } from "./scene-context";

/** A slab with thickness under a card plane. The slab fades into the grid as the camera goes top-down. */
export function NodeView({ node }: { node: FlowNode }) {
  const { store, camera, selectedId, onSelect } = useScene();
  const at = worldPosition(node);
  const size = nodeSize(node.kind);
  const card = useRef<HTMLButtonElement>(null);
  const slab = useRef<Mesh>(null);
  const material = useRef<MeshStandardMaterial>(null);

  useFrame(({ clock }) => {
    const now = Date.now();
    const level = store.intensity(node.id, now);
    const beat = 0.82 + 0.18 * Math.sin(clock.elapsedTime * 3.2 + at.x);
    card.current?.style.setProperty("--glow", String(level * beat));
    if (material.current) material.current.emissiveIntensity = 0.12 + level * 1.1 * beat;
    if (slab.current) slab.current.scale.y = 0.15 + 0.85 * camera.latest().tilt;
  });

  return (
    <group position={[at.x, 0, at.z]}>
      <RoundedBox ref={slab} args={[size.w, 0.2, size.h]} radius={0.09} smoothness={4} position={[0, -0.115, 0]}>
        <meshStandardMaterial
          ref={material}
          color="#0c1330"
          roughness={0.45}
          metalness={0.25}
          emissive={SECTOR_COLORS[node.sector]}
          emissiveIntensity={0.12}
        />
      </RoundedBox>
      <Html
        transform
        position={[0, 0.004, 0]}
        rotation={[-Math.PI / 2, 0, 0]}
        distanceFactor={400 / NOMINAL_PX_PER_UNIT}
        zIndexRange={[20, 10]}
      >
        <NodeCard ref={card} node={node} store={store} selected={selectedId === node.id} onSelect={onSelect} />
      </Html>
    </group>
  );
}
