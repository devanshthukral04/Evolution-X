import { describe, expect, it } from "vitest";
import { histogram, parseSeeds, trainingControls, trajectories } from "./research-math";
import type { Trial } from "@/types/research";

describe("research analytics", () => {
  it("parses matched seeds and rejects duplicates and non-integers", () => {
    expect(parseSeeds("10, 20\n30")).toEqual([10, 20, 30]);
    expect(() => parseSeeds("10,10")).toThrow();
    expect(() => parseSeeds("10,3.1")).toThrow();
  });
  it("preserves counts for both constant and varied fitness distributions", () => {
    expect(histogram([2, 2])).toEqual([{ score: "2.00", count: 2 }]);
    expect(histogram([1, 2, 3, 4]).reduce((total, bin) => total + bin.count, 0)).toBe(4);
    expect(histogram([])).toEqual([]);
  });
  it("leaves species unavailable for legacy episodes and averages matched populations", () => {
    const row = (population: number) => ({ timeline: [{tick: 20, population, species: null }] }) as Trial;
    const arms = [{label: "tick", rows: [row(4), row(8)]}];
    expect(trajectories(arms, "population")).toEqual([{ tick: 20, arm_0: 6 }]);
    expect(trajectories(arms, "species")).toEqual([]);
  });
  it("only enables pause, stop, and resume for compatible lifecycle states", () => {
    expect(trainingControls({status: "running"})).toEqual({pause: true, resume: false, stop: true});
    expect(trainingControls({status: "paused"})).toEqual({pause: false, resume: true, stop: true});
    expect(trainingControls({status: "interrupted", can_restart: true}).resume).toBe(true);
    expect(trainingControls({status: "interrupted", can_restart: false}).resume).toBe(false);
    expect(trainingControls({status: "completed", can_restart: true})).toEqual({pause: false, resume: false, stop: false});
  });
});
