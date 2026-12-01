export type Traits = [size: number, speed: number, sensing: number, efficiency: number];
export type Creature = {
  id: number; x: number; y: number; heading: number; radius: number; sensor: number;
  energy: number; health: number; traits: Traits; depth: number; born: number;
  region?: string; predator?: boolean; infected?: boolean; species?: number; mutated?: boolean;
};
export type Biome = {
  id: string; name: string; palette: string; bounds: [number, number, number, number];
  temperature: number; nutrients: number; movement: number; toxicity: number;
  base_temperature: number; base_nutrients: number;
};
export type Ecology = {
  predators: number; infected: number; attacks: number; predations: number; infections: number;
  recoveries: number; signals: number; migrations: number; food_washed: number;
};
export type Ecosystem = {
  season: string; regions: Biome[];
  hazards: { kind: string; region: string; ends: number; intensity: number }[];
  events: { kind: string; region: string; tick: number; source: string }[];
  chemical: { cols: number; rows: number; cells: [number, number][] };
};
export type Species = { id: number; name: string; color: string; population: number; predator: boolean };
export type PlacementTool = "spawn" | "spawn_predator" | "food" | "obstacle" | "remove_obstacle";
export type Metrics = {
  tick: number; simulation_seconds: number; population: number; food: number;
  food_consumed: number; births: number; deepest_ancestry: number; mean_energy: number | null;
  deaths: Record<string, number>; ecology?: Ecology;
};
export type Frame = {
  epoch: number; revision: number; width: number; height: number; tick_hz: number;
  snapshot_hz?: number;
  playing: boolean; speed: number; seed: number; preset: string; name: string;
  stock: "random" | "champion"; metrics: Metrics; creatures: Creature[];
  persistence?: { id: string | null; saved_at: string | null; dirty: boolean;
    error: string | null; recovered: boolean; autosave: number };
  extinction?: WorldRequest["extinction"];
  interventions?: { mode: string; tick: number; detail: string }[];
  population_history?: { tick: number; population: number; births: number; deaths: number }[];
  food: [id: number, x: number, y: number][];
  obstacles: { x: number; y: number; radius: number }[];
  ecosystem?: Ecosystem | null;
  species?: { active: Species[]; events: { kind: string; species: number; tick: number }[];
    history: { tick: number; populations: Record<string, number> }[] } | null;
};
export type Preset = {
  id: string; name: string; description: string; status: string; palette: string;
  population?: number; food?: number; regeneration?: number; metabolism?: number;
  predators?: number;
};
export type SavedWorld = { id: string; name: string; preset: string; created: string; modified: string;
  tick: number; elapsed: number; population: number };
export type WorldRequest = {
  preset: string; seed?: number; population?: number; food?: number;
  regeneration?: number; metabolism?: number; stock?: "random" | "champion"; playing?: boolean;
  predators?: number;
  name?: string; extinction?: "natural" | "resilience" | "recovery" | "experiment";
  biome?: Biome["id"] | null; drag?: number; reproduction?: boolean; communication?: boolean;
};
export type Inspection = {
  epoch: number; id: number; tick: number; age_ticks: number; energy: number; health: number;
  speed: number; food_eaten: number; body: { radius: number; capacity: number; sensor_range: number };
  acquired: number; spent: number; offspring: number; attack_attempts: number; attack_hits: number; kills: number;
  genome: {
    version: number;
    traits: Record<string, number>; nodes: { key: number; bias: number }[];
    connections: { source: number; target: number; enabled: boolean; weight: number }[];
  } | null;
  ancestry: { creature_id: number; parent_id: number | null; depth: number; born_tick: number }[];
  descendants?: { total: number; records: { creature_id: number; parent_id: number; depth: number; died_tick: number | null }[] };
  last_observation: Record<string, number> | null;
  last_action: { thrust: number; turn: number; feed: boolean; reproduce: boolean; attack: boolean; signal: number } | null;
  activations: Record<string, number> | null;
  origin: string; predator: boolean; infected: boolean; region: string; species_info: Species | null;
};
