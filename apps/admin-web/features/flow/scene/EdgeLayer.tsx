"use client";

import { Line } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import { AdditiveBlending, Color, type InstancedMesh, Object3D } from "three";
import type { Line2 } from "three-stdlib";
import { glowColor } from "../glow";
import type { NodeStatus } from "../types";
import { type EdgeCurve, buildEdgeCurves } from "./edge-curves";
import { useScene } from "./scene-context";

const DOTS_PER_EDGE = 3;
const IDLE_COLOR = "#3a49a6";

/** Every edge is a base line, a wider additive glow line, and travelling data dots. */
export function EdgeLayer() {
  const { graph } = useScene();
  const curves = useMemo(() => buildEdgeCurves(graph), [graph]);
  return (
    <group>
      {curves.map((edge) => (
        <EdgeLine key={edge.id} edge={edge} />
      ))}
      <DataDots curves={curves} />
    </group>
  );
}

function accentFor(edgeId: string): "indigo" | "teal" {
  return edgeId.startsWith("agent-") ? "teal" : "indigo";
}

function EdgeLine({ edge }: { edge: EdgeCurve }) {
  const { store } = useScene();
  const glow = useRef<Line2>(null);
  const base = useRef<Line2>(null);
  const tint = useMemo(() => new Color(), []);
  const lastStatus = useRef<NodeStatus | null>(null);

  useFrame(({ clock }) => {
    if (!glow.current || !base.current) return;
    const now = Date.now();
    const level = store.edgeIntensity(edge.source, edge.target, now);
    const beat = 0.8 + 0.2 * Math.sin(clock.elapsedTime * 3 + edge.seed * 6);
    glow.current.visible = level > 0.01;
    (glow.current.material as unknown as { opacity: number }).opacity = level * beat * 0.55;
    const status = store.edgeStatus(edge.source, edge.target, now);
    if (status === lastStatus.current) return;
    lastStatus.current = status;
    const color = tint.set(glowColor(status, accentFor(edge.id)));
    (glow.current.material as unknown as { color: Color }).color.copy(color);
    (base.current.material as unknown as { color: Color }).color.set(status === "ok" ? IDLE_COLOR : color);
  });

  return (
    <group>
      <Line
        ref={glow}
        points={edge.points}
        color="#818cf8"
        lineWidth={7}
        transparent
        opacity={0}
        depthWrite={false}
        blending={AdditiveBlending}
        visible={false}
      />
      <Line ref={base} points={edge.points} color={IDLE_COLOR} lineWidth={1.4} transparent opacity={0.6} depthWrite={false} />
    </group>
  );
}

function DataDots({ curves }: { curves: EdgeCurve[] }) {
  const { store } = useScene();
  const mesh = useRef<InstancedMesh>(null);
  const dummy = useMemo(() => new Object3D(), []);
  const color = useMemo(() => new Color(), []);
  const idle = useMemo(() => new Color("#6676d8"), []);
  const phases = useRef<number[]>([]);

  useFrame((_, delta) => {
    const instances = mesh.current;
    if (!instances) return;
    const now = Date.now();
    const step = Math.min(delta, 0.1);
    curves.forEach((edge, edgeIndex) => {
      const level = store.edgeIntensity(edge.source, edge.target, now);
      const status = store.edgeStatus(edge.source, edge.target, now);
      const speed = 0.045 + 0.4 * level;
      for (let dot = 0; dot < DOTS_PER_EDGE; dot++) {
        const slot = edgeIndex * DOTS_PER_EDGE + dot;
        const phase = ((phases.current[slot] ?? (dot / DOTS_PER_EDGE + edge.seed) % 1) + step * speed) % 1;
        phases.current[slot] = phase;
        const at = edge.curve.getPointAt(phase);
        dummy.position.copy(at);
        dummy.scale.setScalar(0.034 + 0.085 * level);
        dummy.updateMatrix();
        instances.setMatrixAt(slot, dummy.matrix);
        color.copy(idle).lerp(tint(status, edge.id, level), Math.min(1, 0.15 + level));
        instances.setColorAt(slot, color);
      }
    });
    instances.instanceMatrix.needsUpdate = true;
    if (instances.instanceColor) instances.instanceColor.needsUpdate = true;
  });

  return (
    <instancedMesh
      ref={mesh}
      args={[undefined, undefined, Math.max(1, curves.length * DOTS_PER_EDGE)]}
      frustumCulled={false}
      renderOrder={2}
    >
      <sphereGeometry args={[1, 10, 10]} />
      <meshBasicMaterial transparent depthWrite={false} blending={AdditiveBlending} toneMapped={false} />
    </instancedMesh>
  );
}

const tintScratch = new Color();
function tint(status: NodeStatus, edgeId: string, level: number): Color {
  return tintScratch.set(level > 0 ? glowColor(status, accentFor(edgeId)) : IDLE_COLOR);
}
