# EvolutionX release verification

Raw run data, saved worlds, and generated benchmark JSON live in local directories excluded from Git. The commands below reproduce the study and benchmarks in a fresh checkout.

## Original specification coverage

| Area | Delivered behavior |
| --- | --- |
| Core engine and Living World | Headless fixed ticks, explicit seeds, local spatial indexing, metabolism, collisions, obstacles, inherited morphology, overlapping reproduction, and authoritative live inspection |
| Dynamic ecosystem | Five connected biomes or a single-biome sandbox, seasonal conditions, disease, resource regeneration, droughts, floods, toxicity, and migration |
| Predation and communication | Neural attack and emission outputs, armor and thermal tolerance, defensive sensing, cooldowns, energy costs, and a decaying chemical field |
| Creator and specimen tools | Validated placement, climate and nutrient tuning, mutation and disaster controls, cloning, supported physical trait edits, genome capture, and portable transfer with actual neural inference |
| Species, lineage, extinction | Genetic clustering, stable species identities, emergence and extinction, family branches, mutation sampling, and four configurable extinction responses with visible intervention history |
| World Library and custom setup | All six configurations, names and timestamps, save and restore, rename, duplication, confirmation for deletion, import and export, settings and save status |
| Training Lab | v1 and v2 CPU neuroevolution, visual evaluation replay, headless execution, checkpoints, pause, cancel, resumption, comparison with the initial genome, and validated champion library |
| Experiments | Matched seeds, independent genomes, controlled ecological settings, comparative statistics and exports, and side-by-side replay of two branches from the same durable checkpoint |
| Local persistence | SQLAlchemy and SQLite for worlds and autosave preferences, durable research JSON in its existing directory, and browser-local display settings |

The four primary workspace routes are `/`, `/world`, `/lab`, and `/experiments`. The standalone `/settings` route shares the same controls as the Settings dialog. The [screenshot index](#screenshots) covers desktop and mobile.

## Stronger v2 study

Each independent training run used 24 genomes for 14 generations, three seeded multi-biome worlds per genome, 420 evaluation ticks at 20 Hz, and four CPU evaluation workers. The arena had seven founders, a focal predator, background predator fraction 0.2, a nutrient multiplier of 1.15, and a successful-predation fitness weight of 8. All other weights used their recorded defaults. A total of 3,024 candidate episodes were configured across the three runs, plus separate trace and held-out episodes. Training time was measured on the local Windows host while integration checks were also running.

| Training seed | Training world seeds | Best fitness, generations 1 → 14 | Mean fitness, generations 1 → 14 | Training only | Including lab holdout |
| --- | --- | ---: | ---: | ---: | ---: |
| 42 | 1246156, 1109686, 1474155 | 9.160 → 19.444 | 4.567 → 14.528 | 193.50 s | 198.08 s |
| 137 | 1422362, 1839288, 1683750 | 14.688 → 18.414 | 4.634 → 14.846 | 255.67 s | 265.96 s |
| 251 | 1881291, 1048765, 1173618 | 9.028 → 20.566 | 4.711 → 14.029 | 260.57 s | 265.58 s |

The final comparison used held-out seeds 2026031, 2026103, 2026211, 2026277, 2026379, 2026469, 2026571, and 2026663. Background organisms start with the same heuristic controller across all arms. Each arm uses the same placement, initial resources, and environmental schedule for a given seed. Evolved trials use the focal genome including its physical traits. Baseline runs repeat identical conditions across champion runs, so their sample size counts each unique world once.

| Focal policy | Mean fitness | Survived | Attacks | Hits | Kills |
| --- | ---: | ---: | ---: | ---: | ---: |
| Random | 4.648 | 0/8 | 58 | 4 | 0 |
| Rule-based | 17.082 | 8/8 | 15 | 10 | 3 |
| Evolved, communication enabled | 15.146 | 20/24 | 14 | 0 | 0 |
| Evolved, communication disabled | 15.178 | 20/24 | 16 | 0 | 0 |

Ablation disabled the field inputs, emission and its energy charge, while keeping the champion genome fixed. The mean paired effect was −0.0324 fitness points with a 95% bootstrap interval of −0.0968 to 0.0000 across eight held-out worlds, conditional on three champions. The trials provide no evidence of a communication benefit. The enabled champions emitted on nine ticks across 24 episodes.

The research audit found a confound in the earlier whole-colony protocol. Candidate policies could change all organisms in the colony. The new matched-focal protocol isolates the assigned controller and preserves the older archive under its original semantics. The audit also checked that sensors use bounded values, feed and attack use positive activation thresholds, and fitness pays for acquired resources and successful kills. The v2 prey input reports a scalar proximity in the forward hemisphere. A hit requires a much shorter distance and tighter angle, and attempts consume energy. These constraints plausibly explain some misses, although the study did not isolate their causal contributions. The evolved controllers improved training fitness and sustained survival on most held-out worlds. The rule-based predator retained the highest mean held-out fitness and produced the only kills in this panel.

Local raw records and reproducible settings are in [the study JSON](../experiments/results/milestone-6-study.json). Training run IDs are `d7bd90c30906`, `d9a171bdbd0b`, and `59cce28932fe`. Experiment IDs are `28e542a2094e`, `8d56c665ec4a`, and `07f2da7633ec`. Each run directory includes its champion and resumable generation checkpoint. The [earlier report](../experiments/results/milestone-5-study.json) remains available for its own protocol.

## Automated and browser verification

| Check | Result |
| --- | --- |
| pytest | 71 passed |
| Vitest | 7 passed |
| Playwright | 5 application workflows and 1 isolated process-restart workflow passed |
| Next.js and TypeScript | Production build and type checks passed |
| Windows setup | Created a clean project-local Python environment, installed the locked npm dependencies, and initialized an empty SQLite library and a 48-organism world |
| Desktop and mobile | All six views checked at 1440 × 900 and 410 × 860 in Edge, with zero console errors in the capture run and no horizontal overflow |

Snapshot verification matched the reconstructed world's detailed inspection, biome state, genomes, spatial order, and all saved state byte for byte after 1,300 additional ticks. Recovery verification covered a corrupted newest snapshot, an incompatible older record, a corrupt SQLite file, normal shutdown, and forced process termination with a browser reconnect. The browser restart workflow created a named world, inspected an organism, changed its biome, saved it, stopped and relaunched the backend, restored and compared the checkpoint, trained a controller, transferred it, ran an experiment, and downloaded both research formats.

The Windows launcher verification observed the trainer and two evaluator processes while a training job was paused. The launcher exited cleanly and all three worker processes stopped. After relaunch, the retained generation-one checkpoint resumed and completed generation five. The relaunch also verified an 18 Hz snapshot configuration. [Windows verification record](../experiments/results/verification/m6-windows-resume.json)

The [extended stability run](../experiments/results/milestone-6-stability.json) kept 100 organisms active through 3,599 ticks over 120 seconds. The sampled working set went from 69.4 MiB to 74.2 MiB, with a 74.2 MiB peak. Sampled private memory went from 46.2 MiB to 52.1 MiB. Three periodic SQLite saves and a final save completed. Reloading the final save reproduced the same world frame. The test samples one process and one controlled environment over two minutes.

## Performance

| Active organisms | Headless median simulation ticks/s | Live simulation ticks/s | Browser render median FPS | WebSocket frames/s |
| --- | ---: | ---: | ---: | ---: |
| 100 | 45.6 | 22.8 | 121.9 | 4.1 |
| 300 | 10.9 | 6.1 | 121.6 | 1.0 |

The headless benchmark sampled three 300-tick trials per size. The first headless 100-organism trial delivered 169.0 ticks/s, and subsequent trials delivered 45.6 and 35.7. The browser used Edge's default Intel UHD Direct3D 11 renderer at 1440 × 900 on Windows 11. Both benchmarks maintained the initial population at each size. The simulation ran below its nominal 30 ticks/s during the browser measurements, with the lowest sustained delivery at 300 organisms. The browser interpolated frames independently, so its display FPS does not measure simulation throughput. Recorded host timings varied over the verification session.

[Raw Python timings](../experiments/results/milestone-6-simulation-benchmark.json) · [Raw browser timings](../experiments/results/milestone-6-render-benchmark.json)

## Limits and future research

- The live process owns one active world. Branch replays run independently for up to 120 ticks and can be exported as JSON.
- The world library retains four snapshots per saved world. A process interruption can lose changes after the most recent valid save. The SQLite database itself needs a normal filesystem backup.
- The browser Lab runs one CPU research job at a time. Evaluation replay uses sampled states. Checkpoint resumption repeats a partial generation.
- The genetic clusters, disease rules, and chemical lattice are simplified artificial models. Higher fitness, emission counts, and incidental behavior are insufficient evidence for biological realism or emergent cooperation.
- Future studies could increase the number of independent lineages and test a separate genome schema for directional prey, distance-to-strike, and controlled signal reception. Such experiments should keep the held-out set sealed until the protocol is fixed.

## Repository layout

```text
backend/app/                 Simulation, evolution, research workers, FastAPI and persistence
backend/tests/               Engine, API, research and persistence tests
frontend/src/                App Router routes, PixiJS renderer, plots and client state
frontend/tests/              Playwright scenarios, including an isolated restart workflow
frontend/scripts/            Browser performance and screenshot scripts
presets/                     Reusable named world configurations
scripts/                     Windows setup, startup, studies and benchmarks
docs/media/                  Desktop and mobile verification captures
data/                        Local SQLite data, ignored by source control
experiments/results/         Local study outputs, checkpoints and benchmark evidence
```

## Web verification

With both services running, the following commands check the frontend, exercise the console in installed Microsoft Edge, and measure rendering and streaming throughput. The end-to-end tests create replacement test worlds in the running process, so run them when you are finished with the active in-memory world.

```powershell
$env:Path = @($env:Path, [Environment]::GetEnvironmentVariable('Path', 'Machine'), [Environment]::GetEnvironmentVariable('Path', 'User')) -join ';'
.\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml
npm.cmd --prefix frontend run check
npm.cmd --prefix frontend run test
npm.cmd --prefix frontend run test:e2e
npm.cmd --prefix frontend run build
```

The full restart workflow launches an isolated frontend and backend, owns the test database, and interrupts its own backend process. Run it as a separate command so the regular browser tests can use the normally launched services.

```powershell
$env:EVOLUTIONX_E2E_RESTART = '1'
npm.cmd --prefix frontend run test:e2e
Remove-Item Env:EVOLUTIONX_E2E_RESTART
```

See the [API reference](API.md) for endpoints and payloads.

If your default ports are already in use, set `EVOLUTIONX_FRONTEND_PORT` and `EVOLUTIONX_BACKEND_PORT` in your terminal before starting. The test and render benchmark commands read the same variables.

Set `EVOLUTIONX_SNAPSHOT_HZ` before launch to choose a snapshot target from 8 to 24 Hz. The default is 12 Hz. Physics still advances on fixed simulation ticks, and delivered throughput depends on workload.

## Reproduce the advanced research study

The [verification report](VALIDATION.md) summarizes the Milestone 6 study, tests, and measured performance. The [earlier study](../experiments/results/milestone-5-study.json) is retained. Milestone 6 fixes the earlier comparison protocol by keeping the background colony's starting policy fixed while changing the focal controller. Scores from the different protocols describe different tasks. Use a new output path to reproduce the extended study and its held-out evaluation.

```powershell
.\.venv\Scripts\python.exe -m scripts.research_study --extended --workers 4 --root experiments/results/study-replay --output experiments/results/study-replay.json
.\.venv\Scripts\python.exe -m scripts.benchmark_ecosystem --output experiments/results/simulation-benchmark-replay.json
.\.venv\Scripts\python.exe -m scripts.verify_stability --seconds 120 --output experiments/results/stability-replay.json
```

For a separate browser rendering measurement with the services running, set `EVOLUTIONX_RENDER_DRIVER` to `default` and `EVOLUTIONX_BENCH_POPULATIONS` to `100,300` before invoking `npm.cmd --prefix frontend run benchmark:render`. The render benchmark replaces the active test world.

## Screenshots

| Workspace | Desktop | Mobile |
| --- | --- | --- |
| World Library | [Desktop](media/world-library.png) | [Mobile](media/world-library-mobile.png) |
| World configuration | [Desktop](media/world-configuration.png) | [Mobile](media/world-configuration-mobile.png) |
| Living World | [Desktop](media/living-world.png) | [Mobile](media/living-world-mobile.png) |
| Training Lab | [Desktop](media/training-lab.png) | [Mobile](media/training-lab-mobile.png) |
| Experiments | [Desktop](media/experiments.png) | [Mobile](media/experiments-mobile.png) |
| Settings | [Desktop](media/settings.png) | [Mobile](media/settings-mobile.png) |
