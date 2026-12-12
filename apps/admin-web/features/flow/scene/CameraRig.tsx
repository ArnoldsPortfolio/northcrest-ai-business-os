"use client";

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect } from "react";
import type { OrthographicCamera } from "three";
import { useScene } from "./scene-context";

/** Steps the camera state machine once per frame and applies the result to the orthographic camera. */
export function CameraRig() {
  const { camera: studio } = useScene();
  const camera = useThree((state) => state.camera) as OrthographicCamera;
  const size = useThree((state) => state.size);

  useEffect(() => {
    studio.setViewport({ width: size.width, height: size.height });
  }, [studio, size.width, size.height]);

  useFrame((_, delta) => {
    const frame = studio.step(delta);
    camera.position.set(...frame.position);
    camera.rotation.order = "YXZ";
    camera.rotation.set(-frame.elevation, frame.azimuth, 0);
    camera.zoom = frame.zoom;
    camera.updateProjectionMatrix();
  });

  return null;
}
