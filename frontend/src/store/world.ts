import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Frame, PlacementTool } from "@/types/world";

type Point = { tick: number; population: number; births?: number; deaths?: number };
type State = {
  frame: Frame | null; previous: Frame | null; receivedAt: number; history: Point[];
  connection: "connecting" | "live" | "offline";
  selected: number | null; following: boolean;
  placement: PlacementTool | null;
  accept: (frame: Frame) => void;
  connect: (connection: State["connection"]) => void;
  select: (selected: number | null) => void;
  follow: (following: boolean) => void;
  setPlacement: (placement: PlacementTool | null) => void;
};

export const useWorld = create<State>((set) => ({
  frame: null, previous: null, receivedAt: 0, history: [], connection: "connecting",
  selected: null, following: false, placement: null,
  accept: (frame) => set((state) => {
    if (state.frame && (frame.epoch < state.frame.epoch ||
      (frame.epoch === state.frame.epoch && frame.revision <= state.frame.revision))) return state;
    const same = state.frame?.epoch === frame.epoch;
    const liveSelection = same && frame.creatures.some((creature) => creature.id === state.selected);
    const history = same ? state.history : [];
    const latest = history.at(-1);
    return {
      frame, previous: same ? state.frame : null, receivedAt: performance.now(),
      selected: liveSelection ? state.selected : null, following: liveSelection && state.following,
      placement: same ? state.placement : null,
      history: frame.population_history?.length ? frame.population_history : !latest || frame.metrics.tick - latest.tick >= frame.tick_hz
        ? [...history.slice(-59), { tick: frame.metrics.tick, population: frame.metrics.population }]
        : history,
    };
  }),
  connect: (connection) => set((state) => connection === "offline"
    ? { connection, previous: null, frame: null, selected: null, following: false, history: [], placement: null }
    : { connection: connection ?? state.connection }),
  select: (selected) => set({ selected, following: false }),
  follow: (following) => set({ following }),
  setPlacement: (placement) => set({ placement }),
}));

type Preferences = {
  reduced: boolean; sensors: boolean; chemical: boolean; quality: "high" | "economy";
  update: (patch: Partial<Omit<Preferences, "update">>) => void;
};
export const usePreferences = create<Preferences>()(persist((set) => ({
  reduced: false, sensors: false, chemical: false, quality: "high",
  update: (patch) => set(patch),
}), { name: "evolutionx-display-v1", skipHydration: true }));

export function lerpAngle(from: number, to: number, ratio: number) {
  const turn = Math.atan2(Math.sin(to - from), Math.cos(to - from));
  return from + turn * ratio;
}
