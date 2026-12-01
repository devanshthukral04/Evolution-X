# EvolutionX roadmap

## Milestone 1 — Core simulation

Status: complete on November 30, 2026.

1. Inspect the workspace and toolchain. Create architectural rules, document the simulation design, and record dependency risks.
2. Implement configuration, creature state, fixed-step physics, spatial queries, and food lifecycle. Connect deterministic observations to a random-action baseline through the policy contract.
3. Build the headless CLI. Test determinism, energy accounting, motion, collisions, sensing, food contention, regeneration, and death.
4. Run Windows setup and test commands. Capture repeatable demo output and measure a representative population. Record limitations and stop for approval.

Acceptance requires a standard-library runtime, a verified headless CLI, reproducible output for matching seeds, and passing pytest coverage of the core mechanics.

### Verification

- Windows toolchain: Python 3.13.14, pip 26.1.2, and pytest 9.2.0. Node.js and npm were unavailable on PATH. Frontend dependencies, `package.json`, and `package-lock.json` are scheduled with the frontend in Milestone 3.
- `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1` verified the pinned dependencies, all imports, and the local virtual environment. `pip check` found no conflicts. A clean temporary project copy also passed setup from scratch and launched the demo.
- `.\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml` passed all 22 tests.
- `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1 --seed 42 --ticks 600` produced identical JSON Lines on two runs. At tick 600, 25 of 48 creatures remained, 23 had died of starvation, and the population had consumed 60 food items. The final state digest was `390fc7720f052b9bc66d230004ebfb267781ac2ea980cc7649e9ee30371da4a2`.
- A local CPU benchmark timed `World.step(300)` three times for each population, using fresh default seed-42 worlds with 200 initial food items and the demo's two obstacles. The median was approximately 548 ticks/s at 100 creatures and 189 ticks/s at 300 creatures. The starting populations remained alive throughout those measurements. The timing covered engine steps and excluded initialization, serialization, rendering, and future neural control.

The engine currently uses one body profile and a random-action baseline. Food and solid collisions resolve sequentially by creature ID. Milestone 2 will add neural control, heritable traits, reproduction, and evaluation.

## Milestone 2 — AI and evolution

Status: complete.

Implemented shared neural control, four heritable physical traits, weight and structural mutations, asexual births with energy transfer, ancestry that survives death, and seeded encounter priority. NEAT-Python 2.0.0 runs generation-based selection, mutation, crossover, elitism, and speciation in the Lab. The portable genome can run in the Living World and can be evaluated in the Lab.

### Verification

- `.\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml` passed 43 tests. They cover both baselines, sensory-driven actions, native NEAT parity, transfer in both directions for evaluation, mutations, lineage, energy accounting, and fairer encounter priority. The Milestone 1 food-contention test now checks conservation and one winner for either resolution order.
- Node.js was absent from PATH, standard locations, and Windows uninstall entries. WinGet installed Node.js LTS, and refreshed PATH values resolved Node.js v26.13.1 and npm 11.20.0. Setup verified `.venv` imports and dependency consistency. npm project dependencies remain scheduled for Milestone 3.
- The seed-42 training run evaluated 24 generations with a configured population of 36 and three training seeds per genome. Best training fitness rose from 31.013 in generation 1 to 74.933. The exported champion had six nodes and 15 enabled connections. The measured run took 21.71 seconds. A separate replay took 73.36 seconds and reproduced the learning curve, held-out episodes, and model files.
- The trained model started with 20 Living World founders and produced 26 births in 600 ticks, reaching ancestry depth 2. A separate seed-42 Living World run with random neural founders produced 11 births in 1,200 ticks.
- The local benchmark timed 300 steps for three repeats per policy and population. All creatures remained active. Baseline and neural runs used the same initial geometry and neutral traits, and reproduction was disabled. Median ticks/s were 503 versus 434 at 100 creatures and 158 versus 144 at 300. Timing excludes world initialization and snapshot serialization.

### Held-out results

Twelve matched seeds across the sparse basin and obstructed garden produced the following outcomes. Fitness weights food collection, survival duration, and ending energy.

| Policy | Mean fitness | Fitness sample SD | Mean food | Survived |
| --- | ---: | ---: | ---: | ---: |
| Random actions | 12.11 | 7.17 | 1.42 | 4/12 |
| Rule-based forager | 36.32 | 15.82 | 8.50 | 10/12 |
| Generation-one champion | 30.18 | 10.35 | 6.50 | 11/12 |
| Evolved champion | 48.71 | 27.97 | 12.83 | 9/12 |
| Evolved champion with neutral traits | 37.23 | 18.06 | 8.83 | 11/12 |

The evolved champion outscored the rule-based forager in eight episodes and lost in four. It collected more food on average and survived fewer episodes. The sample covers one training seed, two held-out configurations, and single-creature episodes. Training and evaluation therefore measure foraging, energy use, and survival under these conditions. Continuous reproduction runs in the Living World, and the demonstration records births and ancestry separately.

The [seed-42 run directory](../experiments/results/milestone-2-seed-42/) contains the model checkpoints, training configuration and per-episode results, and benchmark measurements. Use the [simulation and training commands](ALGORITHMS.md#headless-simulation) to reproduce or inspect them. Model checkpoints support transfer and evaluation. Resumable population training, workers, and persistent ancestry are scheduled for later milestones. The tested run maintained one NEAT species. A controlled test exercised multi-species assignment.

## Milestone 3 — Full-stack integration and visuals

Status: complete.

- Added a FastAPI service with one simulation worker, authoritative WebSocket snapshots, validated playback controls, and creature inspection. Verified the saved Milestone 2 champion through the world initialization endpoint.
- Built the World Library and Living World in Next.js, TypeScript, Tailwind CSS, and shadcn/ui. PixiJS renders moving organisms, trait-dependent membranes and tentacles, energy cores, nutrients, motion trails, and birth and death effects. Zustand holds frames and display preferences, Framer Motion handles the library transition, and Recharts displays measured population history.
- The library lists six configurations. Genesis, Survival of the Fittest, Extreme Adaptation's energy-stress arena, and Custom Sandbox are configurable and playable. The predation and chemical signaling configurations, browser Training Lab, Experiments, and world restoration are marked with their scheduled milestones.
- Verified Windows setup and the combined startup script. Enter stopped both local services and FastAPI completed its lifespan shutdown. Local verification used Node.js LTS v26.13.1, npm 11.20.0, Python 3.13.14, and the existing `.venv`.
- Final verification passed 46 pytest tests, including the previous 43, plus 3 Vitest tests and 2 Playwright workflows. TypeScript and the production build passed. Microsoft Edge verification covered desktop and narrow viewports, WebSocket delivery, playback, click selection, live neural topology, follow, pan, zoom, fullscreen, custom world setup, and preferences. The tested desktop workflow reported no browser console errors.

| Starting population | Hardware render FPS | Software render FPS | Hardware-run simulation ticks/s | Hardware-run WebSocket frames/s |
| --- | ---: | ---: | ---: | ---: |
| 48 | 129.0 | 17.9 | 30.1 | 8.9 |
| 100 | 127.7 | 18.4 | 29.8 | 10.6 |

Rendering measurements are five one-second samples in headless Edge at 1440×900. Edge's default backend used Intel UHD Direct3D 11. The software run forced SwiftShader. Reported render FPS counts PixiJS frames in the headless browser. The live API runs one in-memory world and supports up to 100 initial organisms.

Run the Windows launcher and verification commands in the [startup guide](../STARTUP.md) and [verification guide](VALIDATION.md#web-verification). See the [API reference](API.md) and saved [hardware](../experiments/results/milestone-3-renderer-default.json) and [software](../experiments/results/milestone-3-renderer.json) measurements.

## Milestone 4 — Advanced ecosystem

Status: complete.

- Added connected Genesis Zone, Frozen Abyss, Toxic Wasteland, Predator Territory, and Luminous Forest regions. Their temperature, toxicity, resource regeneration, and mobility affect survival. Seasonal conditions, drought, flood washout, toxic events, contact disease, and movement across borders are deterministic for a fixed seed and input sequence.
- Predator attacks and chemical emissions require neural outputs. Combat applies cooldowns, energy costs, armor, and energy transfer. Concentration uses a bounded, decaying spatial field that both the neural sensors and PixiJS overlay read.
- Enabled all six library presets. The Creator tools can add organisms, predators and nutrients, place or remove obstacles, tune biome settings, trigger events, control mutations, and intervene on a selected organism. Species IDs, colors, populations, and recent emergence and extinction events come from the backend.
- Verified v1 checkpoint output parity on migration, exact reproduction of all archived v1 held-out evaluations, and a two-generation v2 NEAT round trip. Archived Milestone 2 training was reused.
- Verification passed 57 pytest tests, 3 Vitest tests, and 3 Playwright workflows. TypeScript and the Next.js production build passed. Edge screenshots verified biome atmospheres and browser workflows exercised authoritative Creator commands.
- Six 75-second headless runs across the Predator vs Prey and Social Evolution presets recorded 8 predation kills, 1,455 biome crossings, and 273,859 successful per-tick emissions. The three runs with 89–100 surviving organisms at the end of the Social Evolution preset averaged approximately 151–208 simulation ticks/s over their full run. These runs demonstrate active mechanisms. The observations do not establish cooperation or collective intelligence.

The [recorded runs](../experiments/results/milestone-4-ecosystem.json), [algorithms](ALGORITHMS.md), and [API reference](API.md) document the verification and model. Species are computational clusters. Live worlds are held in memory until persistence work. Browser Training Lab, experiment management, and saved-world restoration remain scheduled for later milestones.

## Milestone 5 — Training Lab and experiments

Status: complete.

- Added the Lab and Experiments routes, configurable CPU NEAT runs, a Windows spawn process and evaluator pool, WebSocket progress, pause and stop, and data-only JSON checkpoints. Completed generations survive interruption. Resume restarts any partial generation from the previous durable boundary.
- The Lab shows measured fitness and population statistics, trajectories, recorded activation and arena samples, and initial-versus-best topology. The library validates v1/v2 JSON imports, tracks evaluations, and transfers actual genomes into the active Living World. The Living World inspector can also save an evolved organism to the library.
- Experiments share seeds across arms. Study conditions can vary policy, population, mutations, resources, predator density, stress, biome layout, or communication. Saved artifacts include raw outcomes, bounded fitness components, paired summaries, and CSV and JSON exports.
- Windows verification passed 63 pytest tests, 7 Vitest tests, and 5 Playwright workflows, including the previous 63 tests. TypeScript and the production build passed. Verified deterministic checkpoint reconstruction, stopping and resuming training, worker shutdown, responsive frontend during training, genome transfer with preserved connection weights, and desktop and mobile layouts.

### Recorded v2 study

Each run used 14 genomes, eight generations, 220-tick episodes, two training arenas per genome, three CPU evaluation workers, and seven starting organisms per arena. The focal was a predator. The other conditions and fitness weights are in the [study report](../experiments/results/milestone-5-study.json).

| Training seed | Training arena seeds | Initial → final best fitness | End-to-end seconds |
| --- | --- | ---: | ---: |
| 42 | 1246156, 1109686 | 12.838 → 16.415 | 12.03 |
| 137 | 1422362, 1839288 | 12.026 → 15.299 | 11.53 |
| 251 | 1881291, 1048765 | 11.626 → 14.289 | 9.98 |

The six held-out seeds were 2010127, 2010241, 2010323, 2010367, 2010521, and 2010623. Mean held-out fitness was 8.182 for random actions, 18.978 for the rule-based forager, 12.904 for evolved champions with communication, and 13.032 for those same champions with communication disabled. Baselines repeated the same six worlds across the three comparisons. The evolved mean averages 18 champion–world outcomes.

The paired communication-on minus communication-off effect was −0.128 fitness points, with a conditional 95% bootstrap interval of −0.538 to +0.156. The study found no clear advantage under these conditions. The three evolved focal hunters made 48 attacks, landed two hits, and recorded zero kills. The rule-based focal baseline landed 12 hits in 13 attempts and made four kills over its six unique held-out episodes. Two champions made no held-out attacks. A short training schedule and six held-out worlds limit generalization.

### Completed ecosystem performance measurements

| Active organisms | Headless advanced ticks/s | Hardware Edge render FPS | Live simulation ticks/s |
| --- | ---: | ---: | ---: |
| 100 | 167.7 | 105.6 | 30.1 |
| 300 | 51.3 | 111.2 | 30.3 |

Headless timings took the median of three 300-tick runs. Rendering used Edge with Intel UHD Direct3D 11 at 1440×900. Both sizes maintained their starting populations. See the raw [simulation timings](../experiments/results/milestone-5-simulation-benchmark.json), [render timings](../experiments/results/milestone-5-render-benchmark.json), and [desktop and mobile screenshots](../experiments/results/milestone-5-screenshots/).

## Milestone 6 — Persistence and final quality

- Add a SQLite world library with versioned restores, atomic autosaves, four retained snapshots, and compatible-file validation.
- Add portable ecosystem files, saved-world management, branch replays, and visible logs for the four extinction responses.
- Preserve research archives and add configuration import and export, archive deletion, and export metadata.
- Evaluate v2 controllers with a fixed background colony, additional training worlds and generations, and a fresh held-out panel. Preserve the earlier study and its legacy protocol.

[Final verification and original-specification coverage](VALIDATION.md).
