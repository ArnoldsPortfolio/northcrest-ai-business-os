"use client";

import { OrbitControls } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Maximize2, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import type { OrthographicCamera } from "three";
import { sectorColor } from "./sectors";

export type IsoStep = { id: string; title: string; x: number; y: number; live: boolean };
export type IsoEdge = { source: string; target: string };

type ViewApi = { zoomBy: (factor: number) => void; reset: () => void };

function place(step: IsoStep): [number, number, number] {
  return [(step.x - 50) / 4, 0.35, (step.y - 50) / 4];
}

function Bind({ api, onZoom }: { api: React.RefObject<ViewApi>; onZoom: (percent: number) => void }) {
  const camera = useThree((state) => state.camera) as OrthographicCamera;
  const controls = useThree((state) => state.controls);
  api.current = {
    zoomBy(factor) {
      camera.zoom = Math.min(120, Math.max(12, camera.zoom * factor));
      camera.updateProjectionMatrix();
    },
    reset() {
      if (controls && "reset" in controls) (controls as { reset: () => void }).reset();
    },
  };
  useFrame(() => onZoom(Math.round((camera.zoom / 40) * 100)));
  return null;
}

function Stage({ steps, edges, accent, onSelect }: { steps: IsoStep[]; edges: IsoEdge[]; accent: string; onSelect: (id: string) => void }) {
  const byId = useMemo(() => new Map(steps.map((step) => [step.id, step])), [steps]);
  return (
    <group>
      <gridHelper args={[48, 24, accent, "#3f3f46"]} />
      {edges.map((edge) => {
        const from = byId.get(edge.source);
        const to = byId.get(edge.target);
        if (!from || !to) return null;
        const a = place(from);
        const b = place(to);
        const length = Math.max(0.2, Math.hypot(b[0] - a[0], b[2] - a[2]));
        return (
          <mesh
            key={`${edge.source}-${edge.target}`}
            position={[(a[0] + b[0]) / 2, 0.2, (a[2] + b[2]) / 2]}
            rotation={[0, Math.atan2(b[0] - a[0], b[2] - a[2]), 0]}
          >
            <boxGeometry args={[0.06, 0.06, length]} />
            <meshStandardMaterial color="#e4e4e7" emissive="#e4e4e7" emissiveIntensity={0.45} />
          </mesh>
        );
      })}
      {steps.map((step) => (
        // Three meshes are pointer targets. Keyboard selection stays on the 2D cards.
        // biome-ignore lint/a11y/useKeyWithClickEvents: pointer selection on a WebGL mesh
        <mesh key={step.id} position={place(step)} onClick={() => onSelect(step.id)}>
          <boxGeometry args={[1.8, 0.45, 1]} />
          <meshStandardMaterial color={accent} emissive={accent} emissiveIntensity={step.live ? 1 : 0.3} />
        </mesh>
      ))}
    </group>
  );
}

export function IsoView({
  steps,
  edges,
  department,
  onSelect,
}: {
  steps: IsoStep[];
  edges: IsoEdge[];
  department: string;
  onSelect: (id: string) => void;
}) {
  const [zoom, setZoom] = useState(100);
  const api = useRef<ViewApi>({ zoomBy: () => undefined, reset: () => undefined });
  return (
    <div className="relative h-[640px] overflow-hidden rounded-3xl border border-line">
      <Canvas
        orthographic
        dpr={[1, 2]}
        gl={{ antialias: true, alpha: true }}
        camera={{ position: [18, 18, 18], zoom: 40, near: 0.1, far: 400 }}
      >
        <color attach="background" args={["#09090b"]} />
        <ambientLight intensity={0.7} />
        <directionalLight position={[12, 24, 8]} intensity={1.1} />
        <Stage steps={steps} edges={edges} accent={sectorColor(department)} onSelect={onSelect} />
        <OrbitControls makeDefault enableDamping />
        <Bind api={api} onZoom={setZoom} />
      </Canvas>
      <div className="absolute bottom-3 left-3 flex items-center gap-1 rounded-2xl border border-line bg-[var(--card)] px-2 py-1 text-xs text-ink">
        <button type="button" aria-label="Zoom out" className="rounded-lg p-1" onClick={() => api.current.zoomBy(1 / 1.25)}>
          <ZoomOut size={14} />
        </button>
        <output aria-label="Zoom level" className="w-12 text-center tabular-nums">
          {zoom}%
        </output>
        <button type="button" aria-label="Zoom in" className="rounded-lg p-1" onClick={() => api.current.zoomBy(1.25)}>
          <ZoomIn size={14} />
        </button>
        <button type="button" aria-label="Fit to view" className="rounded-lg p-1" onClick={() => api.current.reset()}>
          <Maximize2 size={14} />
        </button>
        <button type="button" aria-label="Reset view" className="rounded-lg p-1" onClick={() => api.current.reset()}>
          <RotateCcw size={14} />
        </button>
      </div>
    </div>
  );
}
