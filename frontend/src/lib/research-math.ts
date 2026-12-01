import type { Job, Results } from "@/types/research";

export function trainingControls(state: Pick<Job, "status" | "can_restart"> | null) {
  if (!state) return { pause: false, resume: false, stop: false };
  return {
    pause: state.status === "running",
    resume: state.status === "paused" || Boolean(state.can_restart &&
      ["stopped", "interrupted", "failed"].includes(state.status)),
    stop: ["starting", "running", "paused", "stopping"].includes(state.status),
  };
}

export function parseSeeds(text: string): number[] {
  const tokens = text.trim().split(/[\s,]+/);
  const seeds = tokens.map(Number);
  if (seeds.length < 2 || seeds.length > 24 || !tokens.every((token) => /^\d+$/.test(token))
      || seeds.some((seed) => !Number.isInteger(seed) || seed > 2_147_483_647)
      || new Set(seeds).size !== seeds.length) {
    throw new Error("Enter 2–24 distinct integer seeds between 0 and 2147483647.");
  }
  return seeds;
}

export function histogram(values: number[]) {
  if (!values.length) return [];
  const min = Math.min(...values), max = Math.max(...values);
  const width = max === min ? 1 : (max - min) / 8;
  const bins = Array.from({ length: max === min ? 1 : 8 }, (_, index) => ({
    score: (min + index * width).toFixed(2), count: 0,
  }));
  for (const value of values) bins[Math.min(bins.length - 1, Math.floor((value - min) / width))].count++;
  return bins;
}

export function trajectories(arms: Results["arms"], metric: "population" | "species" | "births" | "predation") {
  const byTick = new Map<number, Record<string, number>>();
  for (const [index, arm] of arms.entries()) {
    const sums = new Map<number, { sum: number; n: number }>();
    for (const row of arm.rows) for (const point of row.timeline) {
      const value = point[metric];
      if (value === null) continue;
      const sample = sums.get(point.tick) ?? {sum: 0, n: 0};
      sums.set(point.tick, { sum: sample.sum + value, n: sample.n + 1 });
    }
    for (const [tick, value] of sums) {
      const point = byTick.get(tick) ?? { tick };
      point[`arm_${index}`] = value.sum / value.n;
      byTick.set(tick, point);
    }
  }
  return [...byTick.values()].sort((a, b) => a.tick - b.tick);
}
