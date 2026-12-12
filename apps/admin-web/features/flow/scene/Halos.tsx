"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import { AdditiveBlending, Color, type Mesh, type MeshBasicMaterial } from "three";
import { glowColor } from "../glow";
import { nodeSize, worldPosition } from "../layout";
import type { FlowNode } from "../types";
import { glowTexture } from "./glow-texture";
import { useScene } from "./scene-context";

/** A pool of light on the grid under each node. Brightness follows the live pulse. */
export function Halos() {
  const { graph } = useScene();
  return (
    <group>
      {graph.nodes.map((node) => (
        <Halo key={node.id} node={node} />
      ))}
    </group>
  );
}

function Halo({ node }: { node: FlowNode }) {
  const { store } = useScene();
  const mesh = useRef<Mesh>(null);
  const material = useRef<MeshBasicMaterial>(null);
  const at = worldPosition(node);
  const size = nodeSize(node.kind);
  const texture = useMemo(() => glowTexture(), []);
  const tint = useMemo(() => new Color(), []);
  const accent = node.kind === "agent" ? "teal" : "indigo";

  useFrame(({ clock }) => {
    if (!mesh.current || !material.current) return;
    const now = Date.now();
    const level = store.intensity(node.id, now);
    const beat = 0.85 + 0.15 * Math.sin(clock.elapsedTime * 3.2 + at.x);
    material.current.opacity = level * beat * 0.9;
    material.current.color.copy(tint.set(glowColor(store.status(node.id, now), accent)));
    mesh.current.visible = level > 0.01;
    mesh.current.scale.setScalar(1 + 0.08 * Math.sin(clock.elapsedTime * 2 + at.z));
  });

  return (
    <mesh ref={mesh} rotation={[-Math.PI / 2, 0, 0]} position={[at.x, 0.02, at.z]} visible={false} renderOrder={1}>
      <planeGeometry args={[size.w * 2.1, size.h * 3.4]} />
      <meshBasicMaterial ref={material} map={texture} transparent depthWrite={false} blending={AdditiveBlending} toneMapped={false} />
    </mesh>
  );
}
