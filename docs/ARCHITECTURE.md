# Architecture

EvolutionX uses one Python simulation engine for the continuous Living World and the generation-based Training Lab. Both run headlessly from the command line. FastAPI owns the live world's commands and publishes frames. The local Next.js client renders them with PixiJS. Training workers run the same mechanics in Windows-compatible spawned processes.

## Module boundaries

| Module | Responsibility |
| --- | --- |
| `backend.app.config` | Validated world dimensions, timing, seed, population, and resource settings |
| `simulation.world` | Fixed-tick orchestration, deterministic interactions, live controllers, and births |
| `simulation.creature` | Creature state and the observation-to-action policy contract |
| `simulation.physics` | Bounded motion, swept circle collisions, and spatial hashing |
| `simulation.resources` | Food state and the spatial index for consumption and sensing |
| `simulation.sensors` | Relative directional food signals and normalized internal state |
| `evolution.genome`, `evolution.brain` | Versioned portable graph and trait schema, compilation, and action decoding |
| `evolution.mutation`, `evolution.lineage` | Per-world innovation IDs, continuous mutations, and ancestry records |
| `training.lab_genome`, `training.trainer` | NEAT-Python generation loop, trait inheritance, lab speciation, history, and model export |
| `training.evaluator`, `training.baselines` | Matched single-creature episodes, held-out scenarios, and baseline comparisons |
| `training.checkpoints` | Versioned data-only JSON genome artifacts and atomic writes |
| `simulation.demo` | Headless world CLI with JSON Lines metrics for baseline, random neural founders, or trained founders |
| `services.living`, `backend.app.main` | Single-owner simulation worker, validated REST commands, authoritative inspection, and WebSocket frames |
| `services.library`, `simulation.snapshot` | SQLite catalogue, atomic schema-versioned snapshots, deterministic restoration, and import/export |
| `simulation.branches` | Bounded independent branch replays from one saved checkpoint |
| `frontend/src/app`, `frontend/src/store` | World library, microscope console, live frames and bounded population history, and browser display preferences |
| `frontend/src/renderer` | Layered procedural textures, interpolated poses, camera, event effects, and hit testing |

Each world owns separate environment, encounter priority, and genetics RNGs. The random baseline owns its own stream. Replay requires the same configuration, seed, obstacles, Python environment, and policy behavior. Durable snapshots capture RNG states, pending regeneration, ID counters, innovation identities and import mappings, and baseline policy state. Validation reconstructs spatial indexes in their saved bucket order and recompiles the neural networks. The feed-forward network's last inspected activation is rebuilt from the saved observation.

## Shared policy and genome

Genome format v1 defines a feed-forward tanh network with sum aggregation alongside four physical traits. Input keys `-1` through `-7` encode forward, left, right, and rear food signals, then energy, health, and hunger. Output keys `0` through `3` encode thrust, turn, feed, and reproduction attempts. The same compiled network and action mapping run in both modes. The Lab serializes NEAT topology, weights, biases, response, enabled flags, and connection innovations through the adapter. The Living World assigns local innovations and remaps imported hidden keys while preserving the source phenotype.

Genome format v2 appends eight inputs for predators, prey, temperature, and chemical concentration, and two outputs for attack and emission. V1 checkpoints retain the original graph. Importing one into an advanced world remaps hidden keys that coincide with the new outputs and appends zero-bias, disconnected outputs. The Living World uses v2. The web Lab defaults to v2 and supports v1. For the standalone trainer, `--ecosystem` enables v2.

The Lab uses NEAT-Python 2.0.0 for selection, crossover, mutation, elitism, and speciation. Web jobs run in spawned processes. Live offspring copy one parent's genome, then mutate weights, traits, or graph structure. The world registry gives the same directed edge and repeat split stable local IDs across overlapping generations. Lab evolution starts from seeded random populations. Portable champions and resumable population checkpoints serve different purposes.

## Technical risks and next interfaces

The spatial hash can degrade in dense clusters. Collision and feeding resolve sequentially using seeded per-tick permutations so there is no fixed ID priority. Test clustered scenes when increasing population limits. The in-memory ancestry archive grows with births and deaths.

The FastAPI lifespan starts one simulation worker. Commands and ticks execute serially there. The event loop serves cached frame dictionaries and forwards changed revisions to subscribers. The worker time accumulator targets the configured fixed tick rate, with bounded catch-up under load. The API carries epochs to reject actions targeting an earlier world. Each browser maintains a bounded history and reconnects with backoff.

PixiJS projects simulation units into the viewport with one pan and zoom transform. It interpolates poses from two authoritative frames and draws visual traces and lifecycle effects from state changes. Procedural textures use body traits and actual energy for their appearance. The root specimen study is illustrative.

`simulation.ecosystem` owns biome geometry, seasons, event schedules, and the chemical grid. `simulation.world` applies their effects and resolves combat, disease, migration, and Creator interventions on the existing worker. `evolution.species` tracks live computational clusters with stable IDs and a bounded event and population history. PixiJS receives normalized region bounds and snapshots of concentrations and hazards to render the corresponding overlays.

One world is active per backend process. The SQLite library can hold up to 199 saved worlds and retains four committed snapshots per world. It uses write-ahead logging, full synchronous commits, foreign keys and SHA-256 integrity checks. A write commits snapshot, summary and recovery pointer together. Saving and serializing run on the world owner thread between tick batches. Startup loads the most recently active saved world in a paused state. If the latest record is invalid, the loader tries earlier compatible snapshots. Invalid records remain available for diagnosis until they roll out of retention. Display preferences use browser-local storage. The autosave interval is stored in SQLite.

## Research processes and artifacts

`services.research` owns one active research job and its Windows spawn controls. The FastAPI route threads read atomic status files and publish revision changes over WebSockets. The trainer runs in a separate process and distributes ordered candidate evaluations to a spawned CPU pool. Evaluation workers own their own headless worlds and poll shared pause and stop events. The same API remains available to Living World clients during training.

`training.run_checkpoint` reconstructs the pinned NEAT population, species memberships and histories, RNG state, and counter positions from JSON. A checkpoint represents the start of the next generation. After a stop or process interruption, the caller can resume from the latest durable boundary. A partial generation is reevaluated. Champion exports remain standalone portable JSON genomes.

Research assets live under `experiments/results/research`. Training writes status, generation checkpoint data, individual results, and held-out comparisons. Experiment jobs store condition definitions, matched rows, and interval estimates. Champion library entries hold genomes and metadata and can refer to completed training runs. Imports pass through the existing versioned genome validator. Transferring a champion submits a normal command to the Living World worker.

The Lab and Experiments pages render recorded values from these endpoints. The Lab receives timestamped neural activations and sampled world positions from evaluation. The matched-focal protocol keeps the background colony's starting policy fixed across arms and changes the focal policy or the explicit intervention. Archived Milestone 5 comparisons used the legacy whole-colony protocol. Configuration imports validate through Pydantic and use the same settings as a new run. Research JSON exports record timestamp and count next to the artifacts. The branch comparison tool runs two isolated, bounded replays from the same checkpoint and exports their sampled states.

```mermaid
flowchart LR
    UI[Next.js browser] -->|Validated REST commands| API[FastAPI]
    API -->|Serialized work| World[Python world owner]
    World -->|Atomic snapshots and metadata| DB[(SQLite world library)]
    DB -->|Validated restore| World
    World -->|Immutable frames| API
    API -->|World WebSocket| UI
    UI -->|Frame interpolation| Pixi[PixiJS microscope]
    API -->|Job settings and controls| Research[Spawned NEAT process]
    Research -->|Ordered evaluation| CPU[CPU evaluator pool]
    Research -->|Checkpoints and results| Files[Research artifact directory]
    Files --> API
    API -->|Research WebSocket| UI
```
