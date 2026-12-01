export type ResearchKind = "lab" | "experiments";
export type Status = "starting" | "running" | "paused" | "stopping" | "completed" | "failed" | "stopped" | "interrupted";
export type Arena = {
  layout: "multi" | "genesis" | "frozen" | "toxic" | "predator" | "luminous" | "legacy";
  population: number; predators: number; resources: number; stress: number;
  communication: boolean; mutation: number; focal: "prey" | "predator";
  protocol?: "legacy_colony" | "matched_focal";
};
export const defaultArena: Arena = {
  layout: "multi", population: 8, predators: 0.2, resources: 1, stress: 0, communication: true, mutation: 0.25, focal: "prey", protocol: "matched_focal",
};
export const defaultFitness = { survival: 8, food: 6, efficiency: 3, reproduction: 2, adaptation: 2, exploration: 1, predation: 5 };
export type Fitness = typeof defaultFitness;
export type LabSettings = {
  name: string; genome_version: 1 | 2; seed: number; population: number; generations: number;
  ticks: number; training_seeds: number; workers: number; weight_mutation: number; node_mutation: number;
  connection_mutation: number; trait_mutation: number; crossover: number; compatibility: number;
  elite: number; patience: number; target: number | null; checkpoint_interval: number; arena: Arena; fitness: Fitness;
};
export const defaultLab: LabSettings = {
  name: "Neural adaptation", genome_version: 2, seed: 42, population: 18, generations: 12,
  ticks: 240, workers: 2, training_seeds: 2, weight_mutation: 0.7, node_mutation: 0.13,
  connection_mutation: 0.18, trait_mutation: 0.35, crossover: 0.8, compatibility: 2.2,
  elite: 1, patience: 0, target: null, checkpoint_interval: 5, arena: defaultArena, fitness: defaultFitness,
};
export type Arm = { label: string; policy: "random" | "rule" | "evolved"; champion: string | null; arena: Arena };
export type ExperimentSettings = { name: string; seeds: number[]; ticks: number; workers: number; arms: Arm[]; fitness: Fitness };
export type Statistics = { n: number; mean: number | null; median: number | null; sd: number | null; ci95: [number, number] | null };
export type Summary = { label: string; metrics: Record<string, Statistics>; paired_fitness_delta: Statistics };
export type Generation = {
  generation: number; best: number; mean: number; median: number; distribution: number[];
  population: number; species: number; nodes: number; connections: number; survived: number;
  food: number; offspring: number; kills: number; emissions: number;
};
export type Genome = {
  version: number; traits: Record<string, number>;
  nodes: { key: number; bias: number; response: number }[];
  connections: { source: number; target: number; weight: number; innovation: number; enabled: boolean }[];
};
export type Champion = {
  id: number | string; fitness: number | null; generation?: number; genome: Genome;
  activations: { tick: number; values: Record<string, number>; arena?: {
    width: number; height: number; creatures: {id: number; x: number; y: number; predator: boolean; radius: number}[];
    food: [id: number, x: number, y: number][];
  }}[];
  components?: Fitness;
};
export type JobItem = { id: string; name: string; status: Status; created: string; generation: number; elapsed: number };
export type Job = JobItem & {
  kind: ResearchKind; phase: string; revision: number; completed: number; total: number; can_restart?: boolean;
  settings: LabSettings | ExperimentSettings; throughput?: number; history?: Generation[];
  initial?: Champion; best?: Champion; summary?: Summary[]; error?: string; termination?: string;
  training_seeds?: number[]; heldout_seeds?: number[]; training_seconds?: number;
};
export type ChampionItem = { id: string; name: string; source: string; version: number; fitness: number | null };
export type Evaluation = { id: string; kind: string; name: string; metrics: Record<string, Statistics> };
export type Trial = {
  seed: number; ticks: number; age_ticks: number; fitness: number; survived: boolean; food: number;
  efficiency: number; population: number; species: number | null; offspring: number; kills: number;
  attack_attempts: number; attack_hits: number; emissions: number; components: Fitness;
  timeline: { tick: number; population: number; species: number | null; births: number; predation: number }[];
};
export type Results = {
  settings: ExperimentSettings | LabSettings; arms: { label: string; rows: Trial[] }[];
  summary: Summary[]; elapsed: number;
};
