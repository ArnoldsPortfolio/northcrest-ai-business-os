"use client";

import { createContext, useContext } from "react";
import type { PulseStore } from "../pulse-store";
import type { StudioCamera } from "../studio-camera";
import type { FlowGraph } from "../types";

export type SceneValue = {
  graph: FlowGraph;
  camera: StudioCamera;
  store: PulseStore;
  selectedId: string | null;
  onSelect: (id: string) => void;
};

export const SceneContext = createContext<SceneValue | null>(null);

export function useScene(): SceneValue {
  const value = useContext(SceneContext);
  if (!value) throw new Error("useScene must be used inside the studio canvas");
  return value;
}
