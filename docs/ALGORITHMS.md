# Simulation algorithms

On each tick, the world collects actions from the tick's starting state. It then resolves movement in a seeded shuffled order, followed by feeding and metabolism in a fresh shuffled order. The independent priority stream prevents a permanent lower-ID advantage. Each creature uses its own acceleration, speed cap, and radius. Swept circle tests stop movement at first contact with obstacles or other creatures, including when the proposed endpoint lies beyond an obstacle. Drag and angular speed caps apply at the fixed timestep.

A uniform spatial hash buckets entity centers. Radius queries first visit intersecting buckets, then filter by squared distance. Swept collision queries include the movement length and maximum collider radius, so a collider can be found before the creature reaches it. The creature index is updated after each accepted movement. The food index is updated immediately on each spawn or consumption.

Food cues cover four body-relative quadrants and each reports the strongest nearby signal, using `1 - distance / sensor_range`. When choosing food to consume, equal-distance targets use the lowest ID. Energy, health, and hunger are normalized to the unit interval. Maximum thrust and turning are bounded by the policy contract.

With the feed action active, a creature consumes up to one touching food item per tick if it can store energy. Unstored energy is counted separately. Food regeneration uses a fixed tick schedule accumulated from the configured per-second rate and discards unused opportunities at capacity. The energy ledger tracks initial energy, energy gained from food, energy spent on metabolism and thrust, and energy removed from dead creatures.

Metabolism subtracts basal and thrust energy costs every tick. If the available energy cannot cover those costs, the unmet fraction determines starvation damage. Health stays constant when energy covers the tick. A creature dies when its health reaches zero or it reaches its lifetime cap. Extinction is permanent in the current engine.

## Physical evolution and continuous reproduction

Four multipliers range from 0.75 to 1.25. Size increases body radius and changes energy capacity and basal demand by its square. Larger bodies move more slowly and can reach farther to feed. Speed raises top speed and acceleration while increasing thrust cost quadratically. Sensing raises detection radius and basal demand. Efficiency lowers basal demand and acceleration. All four drive the same mechanics in both modes.

A neural controller can attempt reproduction after two seconds of simulated age. Reproduction requires at least 75% of the parent's energy capacity, available space, and a free population slot. A successful birth transfers the smaller of 35% of parent energy or 40% of child capacity to the offspring. It starts a two-second cooldown and records the parent and ancestry depth. Newborns receive their first action on the following tick. Lineage records remain available after death.

Continuous mutation perturbs traits, biases, and weights, can split an enabled edge into two through a new hidden node, and can add an acyclic edge. For each world, an edge's endpoints identify its innovation and the parent edge's innovation identifies a repeated split. The Lab separately uses NEAT's generation-based reproduction and crossover. The portable graph schema supports transfer and evaluation across both modes.

## Training and evaluation

Every training candidate runs three single-creature episodes from matched food layouts and headings. The default objective is `10 × survival fraction + 3 × food consumed + 2 × ending energy fraction`. Reproduction is disabled during evaluations. The Living World uses the reproduction output when conditions permit.

The training champion is selected from the training episodes. The final report then compares it with the generation-one champion, the random-action baseline, the rule-based forager, and a copy of the champion with all traits set to 1. The held-out suite has twelve matched seeds across two unfamiliar configurations. Results include per-episode outcomes, mean and sample standard deviation, and paired wins and losses.

## Advanced ecosystem

Five rectangles tile the arena. Organisms migrate by crossing boundaries through the normal motion and collision system. A 96-second seasonal cycle shifts all temperatures by a sinusoid with a 7 °C amplitude and changes nutrient regeneration. Frozen Abyss slows movement and has low nutrient growth. Genesis Zone has low thermal stress and balanced resources. Luminous Forest has the highest nutrient growth. Toxic Wasteland imposes health damage and higher metabolism. Predator Territory favors movement and concentrates predator founders.

Thermal stress is the distance from 22 °C beyond a tolerance band. It increases energy demand and health damage and reduces mobility. Drought adds heat and reduces growth. Flood slows organisms and removes local nutrients through seeded washout. Toxic events increase the local hazard and suppress growth. The first scheduled event occurs at 38 seconds. Subsequent intervals are seeded and range from 28 to 45 seconds. Creator events use simulation time.

Predator founders and their descendants have a heritable role. An attack output requests a hit in a short forward arc. An eligible attempt spends 1.35 energy, including a miss, and starts an approximately 0.65-second cooldown. Damage is inversely proportional to armor. Armor reduces top speed, while thermal tolerance costs additional basal energy. On a kill, up to 72% of the prey's remaining energy transfers to the predator, limited by available capacity. Only the remaining energy counts as removed from the population.

Disease operates on abstract digital-organism state. An introduced case becomes infectious after one simulated second. Nearby contacts use a seeded probability at approximately 5 Hz, derived from contact count and interval length. Infection lasts eight seconds in total, increases basal demand, and reduces health. Recovery restores a small amount of health and confers 12 seconds of temporary immunity.

The chemical field uses a saturated 24×14 lattice with no-flux edges. At about 5 Hz it applies a convex four-neighbor diffusion step and exponential decay. Signal output spends energy in proportion to emission strength. Organisms sense the local concentration and two samples offset sideways relative to heading. Emission is observable, and cooperation requires separate controlled evidence.

Living World species are computational clusters. Assignment compares aligned innovation weights, topology, and physical traits against extant representatives of the same role. Growth, extinction, and migration measurements are independent. Cluster names and colors persist for the lifetime of each ID, and population samples and recent events have bounded histories.

## Research fitness and comparisons

Each episode scores the first founder, the focal organism. The other founders follow the same policy under the same episode conditions. Positions and headings are drawn from a separate seed-derived stream, so comparable arms start with the same layout. NEAT candidates reuse the same training seeds in each generation. Its held-out test uses a separate, fixed set. The random-action and rule-based controls do not emit signals. The rule-based predator attacks when it detects nearby prey ahead.

The fitness score is a weighted sum of bounded components. Each individual generation artifact retains the per-episode components and their per-genome means.

| Component | Calculation |
| --- | --- |
| Survival | Fraction of episode ticks lived |
| Food | Food items divided by 12, capped at 1 |
| Efficiency | Energy acquired divided by energy acquired plus spent, with zero when nothing was acquired |
| Reproduction | Successful offspring divided by 3, capped at 1 |
| Adaptation | Health accumulated during stressful exposure, divided by full episode ticks |
| Exploration | Unique coarse cells beyond the starting cell, divided by 20 and capped at 1 |
| Predation | Confirmed kills divided by 3, capped at 1 |

Raw movement, attacks, and emissions have no positive reward. The latter two can incur energy costs. Nutrition, energy balance, exposure, and survival are tracked by the same world mechanics that the browser uses.

Outcome summaries report sample size, mean, median, sample standard deviation, and a seeded percentile bootstrap interval. Paired effects subtract the first arm's fitness at the same seed. For the milestone communication study, the bootstrap resamples held-out seeds after averaging within each seed across the three trained champions. Those intervals are conditional on the trained champions. The ablation removes both signal sensing and emission costs for the same genomes. It measures the net effect of this communication system under the tested conditions.


## Headless simulation

`dev.ps1` launches the random-action baseline without arguments. Both simulation modes run on CPU.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1
```

To change the seed or run length, pass arguments to the startup script. Each JSON line reports population, food, deaths, energy accounting, and a digest of the visible world state. Matching seeds and settings produce repeatable output in the same Python environment.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1 --seed 7 --ticks 900 --report-every 150
.\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml
```

## Run neural creatures

This starts with randomly initialized neural networks and a food density that makes births easy to observe. The output includes births and the deepest recorded ancestry.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1 --policy neural --seed 42 --food 500 --ticks 1200 --report-every 300
```

For a headless advanced ecosystem, add `--ecosystem --predators 0.15`. Add `--ecosystem` to the training command to use version-2 genomes and the biome engine in the existing single-creature evaluation protocol.

## Train, evaluate, and transfer a model

Choose a new output directory for each run. The training command saves the learning curve, per-episode held-out results, the champion and initial champion, and periodic best-model checkpoints. See `--help` for episode length, fitness weights, and checkpoint frequency. Mutation and speciation settings live in [neat_config.ini](../backend/app/training/neat_config.ini).

```powershell
.\.venv\Scripts\python.exe -m backend.app.training.trainer --seed 42 --population 36 --generations 24 --output experiments/results/my-run-42
.\.venv\Scripts\python.exe -m backend.app.training.evaluator --genome experiments/results/my-run-42/champion.json --initial-champion experiments/results/my-run-42/initial-champion.json --output experiments/results/my-run-42/heldout.json
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1 --genome experiments/results/my-run-42/champion.json --creatures 20 --ticks 600
.\.venv\Scripts\python.exe -m scripts.benchmark --genome experiments/results/my-run-42/champion.json
```

The standalone evaluator uses the default fitness weights. You can also evaluate a Living World creature by saving `world.genome(creature_id)` with `backend.app.training.checkpoints.save_genome` and passing that file to the evaluator.
