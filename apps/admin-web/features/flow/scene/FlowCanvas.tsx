"use client";

import { Canvas, useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { Group } from "three";
import { CameraRig } from "./CameraRig";
import { EdgeLayer } from "./EdgeLayer";
import { Floor } from "./Floor";
import { Halos } from "./Halos";
import { NodeView } from "./NodeView";
import { SceneContext, type SceneValue, useScene } from "./scene-context";

/** Everything above the floor shares one lift, so edges stay glued to the cards while the stage settles onto the grid. */
function Stage() {
  const { graph, camera } = useScene();
  const group = useRef<Group>(null);
  useFrame(() => {
    if (group.current) group.current.position.y = camera.latest().lift;
  });
  return (
    <group ref={group}>
      <EdgeLayer />
      {graph.nodes.map((node) => (
        <NodeView key={node.id} node={node} />
      ))}
    </group>
  );
}

export default function FlowCanvas(props: SceneValue) {
  return (
    <Canvas
      orthographic
      dpr={[1, 2]}
      gl={{ antialias: true, alpha: true }}
      camera={{ position: [40, 40, 40], zoom: 40, near: 0.1, far: 400 }}
    >
      <SceneContext.Provider value={props}>
        <CameraRig />
        <ambientLight intensity={0.9} />
        <directionalLight position={[12, 24, 8]} intensity={1.2} />
        <Floor />
        <Halos />
        <Stage />
      </SceneContext.Provider>
    </Canvas>
  );
}
