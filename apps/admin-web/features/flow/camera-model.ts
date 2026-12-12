import { type Bounds, NOMINAL_PX_PER_UNIT, type Vec2 } from "./layout";

/** A dimetric take on isometric: steep enough to read the cards, turned less than 45° so the rows stay wide. */
export const ISO_ELEVATION = (40 * Math.PI) / 180;
export const FLAT_ELEVATION = Math.PI / 2;
export const ISO_AZIMUTH = (34 * Math.PI) / 180;
export const MIN_ZOOM = 12;
export const MAX_ZOOM = 260;

export type Pose = { elevation: number; azimuth: number };
export type Viewport = { width: number; height: number };

export const clamp = (value: number, min: number, max: number): number => Math.min(max, Math.max(min, value));
export const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;

export function smoothstep(edge0: number, edge1: number, value: number): number {
  const t = clamp((value - edge0) / (edge1 - edge0), 0, 1);
  return t * t * (3 - 2 * t);
}

/** Cursor near the top of the canvas gives full isometric. Near the bottom gives flat top-down. Dead zones at both ends. */
export function tiltFromPointer(fractionY: number): number {
  return 1 - smoothstep(0.15, 0.85, clamp(fractionY, 0, 1));
}

/** Frame-rate independent easing toward a goal. */
export function damp(current: number, goal: number, lambda: number, dt: number): number {
  return lerp(current, goal, 1 - Math.exp(-lambda * dt));
}

/** tilt 1 = isometric, 0 = flat. Orbit yaw fades out as the view flattens so top-down is always axis aligned. */
export function poseFor(tilt: number, yaw: number): Pose {
  return {
    elevation: lerp(FLAT_ELEVATION, ISO_ELEVATION, tilt),
    azimuth: tilt * (ISO_AZIMUTH + yaw),
  };
}

export function liftFor(tilt: number): number {
  return 0.06 + 0.62 * tilt;
}

export function cameraOffset(pose: Pose, distance: number): [number, number, number] {
  const horizontal = Math.cos(pose.elevation);
  return [
    distance * Math.sin(pose.azimuth) * horizontal,
    distance * Math.sin(pose.elevation),
    distance * Math.cos(pose.azimuth) * horizontal,
  ];
}

/** Screen axes expressed on the ground plane. */
export function screenAxes(pose: Pose): { right: Vec2; forward: Vec2 } {
  return {
    right: { x: Math.cos(pose.azimuth), z: -Math.sin(pose.azimuth) },
    forward: { x: -Math.sin(pose.azimuth), z: -Math.cos(pose.azimuth) },
  };
}

/** Largest zoom (pixels per world unit) at which every corner of the bounds is on screen. */
export function fitZoom(bounds: Bounds, viewport: Viewport, pose: Pose, padding = 28): number {
  const { right, forward } = screenAxes(pose);
  const corners: Vec2[] = [
    { x: bounds.minX, z: bounds.minZ },
    { x: bounds.maxX, z: bounds.minZ },
    { x: bounds.minX, z: bounds.maxZ },
    { x: bounds.maxX, z: bounds.maxZ },
  ];
  const across = corners.map((c) => c.x * right.x + c.z * right.z);
  const up = corners.map((c) => (c.x * forward.x + c.z * forward.z) * Math.sin(pose.elevation));
  const spanX = Math.max(...across) - Math.min(...across);
  const spanY = Math.max(...up) - Math.min(...up);
  const fit = Math.min((viewport.width - padding * 2) / spanX, (viewport.height - padding * 2) / spanY);
  return clamp(fit, MIN_ZOOM, MAX_ZOOM);
}

export function zoomPercent(zoom: number): number {
  return Math.round((zoom / NOMINAL_PX_PER_UNIT) * 100);
}
