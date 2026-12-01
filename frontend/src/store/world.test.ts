import { beforeEach, describe, expect, it } from "vitest";
import { lerpAngle, useWorld } from "./world";
import type { Frame } from "../types/world";

const makeFrame = (epoch = 1, revision = 1, tick = 0): Frame => ({
  epoch, revision, width: 384, height: 225, tick_hz: 30, playing: true, speed: 1,
  seed: 42, preset: "genesis", name: "Genesis", stock: "random",
  food: [], obstacles: [],
  creatures: [{ id: 1, x: 10, y: 10, heading: 0, radius: 2, sensor: 10, energy: 1, health: 1,
    traits: [1, 1, 1, 1], depth: 0, born: 0 }],
  metrics: { tick, simulation_seconds: tick / 30, population: 1, food: 0, food_consumed: 0,
    births: 0, deepest_ancestry: 0, mean_energy: 5, deaths: { starvation: 0, old_age: 0 } },
});

beforeEach(() => useWorld.getState().connect("offline"));

describe("live frame state", () => {
  it("discards delayed responses and keeps prior positions for interpolation", () => {
    useWorld.getState().accept(makeFrame());
    useWorld.getState().accept(makeFrame(1, 3, 5));
    useWorld.getState().accept(makeFrame(1, 2, 2));
    const { frame, previous } = useWorld.getState();
    expect(frame?.metrics.tick).toBe(5);
    expect(previous?.metrics.tick).toBe(0);
  });
  it("clears selection, camera following and history across a reset", () => {
    useWorld.getState().accept(makeFrame());
    useWorld.getState().select(1);
    useWorld.getState().follow(true);
    useWorld.getState().accept(makeFrame(1, 2, 60));
    expect(useWorld.getState().history).toHaveLength(2);
    useWorld.getState().accept(makeFrame(2, 3));
    const { selected, following, history, previous } = useWorld.getState();
    expect(selected).toBeNull();
    expect(following).toBe(false);
    expect(history).toHaveLength(1);
    expect(previous).toBeNull();
  });
  it("interpolates rotations across zero via the shortest path", () => {
    expect(lerpAngle(Math.PI * 2 - 0.1, 0.1, 0.5)).toBeCloseTo(Math.PI * 2);
  });
});
