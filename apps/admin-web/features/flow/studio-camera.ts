import {
  MAX_ZOOM,
  MIN_ZOOM,
  type Pose,
  type Viewport,
  cameraOffset,
  clamp,
  damp,
  fitZoom,
  liftFor,
  poseFor,
  screenAxes,
  tiltFromPointer,
  zoomPercent,
} from "./camera-model";
import { type Bounds, type Vec2, boundsCenter } from "./layout";

export type CameraMode = "2d" | "3d";

export type CameraSnapshot = { mode: CameraMode; zoomPercent: number; tiltPercent: number; cursorTilt: boolean };

export type CameraFrame = {
  position: [number, number, number];
  elevation: number;
  azimuth: number;
  zoom: number;
  tilt: number;
  lift: number;
  target: Vec2;
};

const EASE = 7;
const CAMERA_DISTANCE = 80;

/**
 * The camera state machine behind Flow Studio. It knows nothing about the DOM or three.js:
 * input handlers feed it numbers, and the scene asks it for a frame.
 */
export class StudioCamera {
  private mode: CameraMode = "3d";
  private cursorTilt = true;
  private manualTilt = 1;
  private hoverY: number | null = null;
  private yaw = 0;
  private yawGoal = 0;
  private tilt = 1;
  private zoom = 40;
  private zoomGoal = 40;
  private target: Vec2;
  private targetGoal: Vec2;
  private viewport: Viewport | null = null;
  /** While true the zoom and centre keep tracking the fit as the tilt changes. Any manual zoom or pan turns it off. */
  private autoFit = true;
  private listeners = new Set<() => void>();
  private snap: CameraSnapshot;
  private lastFrame: CameraFrame | null = null;

  constructor(private readonly bounds: Bounds) {
    this.target = boundsCenter(bounds);
    this.targetGoal = { ...this.target };
    this.snap = this.buildSnapshot();
  }

  setViewport(viewport: Viewport): void {
    const first = this.viewport === null;
    this.viewport = viewport;
    if (first) this.fit(true);
    this.publish();
  }

  setMode(mode: CameraMode): void {
    if (this.mode === mode) return;
    this.mode = mode;
    if (mode === "2d") this.yawGoal = 0;
    this.fit();
    this.publish();
  }

  setCursorTilt(on: boolean): void {
    this.cursorTilt = on;
    if (on) this.mode = "3d";
    this.publish();
  }

  /** The slider. Taking manual control turns cursor tilt off. */
  setManualTilt(value: number): void {
    this.manualTilt = clamp(value, 0, 1);
    this.cursorTilt = false;
    this.mode = this.manualTilt === 0 ? "2d" : "3d";
    this.fit();
    this.publish();
  }

  /** Called on hover and during a drag. fractionY is the pointer height inside the canvas, 0 at the top. */
  pointerMoved(fractionY: number): void {
    this.hoverY = clamp(fractionY, 0, 1);
  }

  orbit(dx: number, dy: number): void {
    if (this.mode === "2d") return;
    this.yawGoal += dx * 0.006;
    if (this.cursorTilt) return;
    this.manualTilt = clamp(this.manualTilt - dy / 320, 0, 1);
  }

  pan(dx: number, dy: number): void {
    this.autoFit = false;
    const axes = screenAxes(poseFor(this.tilt, this.yaw));
    const sin = Math.max(0.35, Math.sin(poseFor(this.tilt, this.yaw).elevation));
    this.targetGoal = {
      x: this.targetGoal.x - (axes.right.x * dx) / this.zoom + (axes.forward.x * dy) / (this.zoom * sin),
      z: this.targetGoal.z - (axes.right.z * dx) / this.zoom + (axes.forward.z * dy) / (this.zoom * sin),
    };
  }

  panByKey(dx: number, dy: number): void {
    this.pan(dx * 60, dy * 60);
  }

  zoomBy(factor: number): void {
    this.autoFit = false;
    this.zoomGoal = clamp(this.zoomGoal * factor, MIN_ZOOM, MAX_ZOOM);
  }

  fit(immediate = false): void {
    if (!this.viewport) return;
    this.autoFit = true;
    this.zoomGoal = fitZoom(this.bounds, this.viewport, poseFor(this.tiltGoal(), this.yawGoal));
    this.targetGoal = boundsCenter(this.bounds);
    if (!immediate) return;
    this.zoom = this.zoomGoal;
    this.target = { ...this.targetGoal };
    this.tilt = this.tiltGoal();
  }

  reset(): void {
    this.mode = "3d";
    this.cursorTilt = true;
    this.manualTilt = 1;
    this.hoverY = null;
    this.yawGoal = 0;
    this.fit();
    this.publish();
  }

  private tiltGoal(): number {
    if (this.mode === "2d") return 0;
    if (this.cursorTilt && this.hoverY !== null) return tiltFromPointer(this.hoverY);
    return this.manualTilt;
  }

  /** Advances the easing by dt seconds and returns where the camera should be. */
  step(dt: number): CameraFrame {
    const step = Math.min(dt, 0.1);
    this.trackFit();
    this.tilt = damp(this.tilt, this.tiltGoal(), EASE, step);
    this.yaw = damp(this.yaw, this.yawGoal, EASE, step);
    this.zoom = damp(this.zoom, this.zoomGoal, EASE, step);
    this.target = { x: damp(this.target.x, this.targetGoal.x, EASE, step), z: damp(this.target.z, this.targetGoal.z, EASE, step) };
    this.publish();
    this.lastFrame = this.frame();
    return this.lastFrame;
  }

  private trackFit(): void {
    if (!this.autoFit || !this.viewport) return;
    this.zoomGoal = fitZoom(this.bounds, this.viewport, poseFor(this.tilt, this.yaw));
    this.targetGoal = boundsCenter(this.bounds);
  }

  /** The frame computed by the latest step. Scene parts read this so they all agree within one render. */
  latest(): CameraFrame {
    return this.lastFrame ?? this.frame();
  }

  frame(): CameraFrame {
    const pose: Pose = poseFor(this.tilt, this.yaw);
    const offset = cameraOffset(pose, CAMERA_DISTANCE);
    return {
      position: [this.target.x + offset[0], offset[1], this.target.z + offset[2]],
      elevation: pose.elevation,
      azimuth: pose.azimuth,
      zoom: this.zoom,
      tilt: this.tilt,
      lift: liftFor(this.tilt),
      target: this.target,
    };
  }

  getSnapshot = (): CameraSnapshot => this.snap;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  private buildSnapshot(): CameraSnapshot {
    return { mode: this.mode, zoomPercent: zoomPercent(this.zoom), tiltPercent: Math.round(this.tilt * 100), cursorTilt: this.cursorTilt };
  }

  private publish(): void {
    const next = this.buildSnapshot();
    const same =
      next.mode === this.snap.mode &&
      next.zoomPercent === this.snap.zoomPercent &&
      next.tiltPercent === this.snap.tiltPercent &&
      next.cursorTilt === this.snap.cursorTilt;
    if (same) return;
    this.snap = next;
    for (const listener of this.listeners) listener();
  }
}
