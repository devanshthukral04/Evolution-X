# EvolutionX

EvolutionX is an artificial-life simulator and research workspace for studying how digitally evolved organisms behave in changing environments. Create an ecosystem, watch populations survive and reproduce, or train a neural controller and transfer it into a live world. Save the ecosystem and use the same starting point to compare different conditions.

[Start EvolutionX on Windows](STARTUP.md) · [Browse screenshots](#screenshots) · [Read the verification report](docs/VALIDATION.md)

![Living World showing five biome regions and the organism inspector](docs/media/living-world.png)

## World Library

Create a world from a preset, customize the starting conditions, or resume a saved ecosystem. Quick Start opens Genesis immediately. For a repeatable starting point, choose a seed and set the founder population, food supply, nutrient regeneration, basal energy demand, predator fraction, and founder genomes.

| Preset | What it lets you explore |
| --- | --- |
| **Genesis** | A balanced starting environment for observing survival and early adaptation. |
| **Survival of the Fittest** | Scarce nutrients and stronger competition for energy. |
| **Predator vs Prey** | A larger predator population in the same five-biome ecosystem. |
| **Social Evolution** | A densely populated world where organisms have more opportunities to send and sense costly chemical signals. |
| **Extreme Adaptation** | Higher energy demands and a denser obstacle layout. |
| **Custom Sandbox** | Configure your own conditions, including the biome layout, fluid drag, reproduction, and chemical communication. |

## Living World

- **Movement and survival.** Organisms move and collide with each other and with obstacles. They spend energy on movement and metabolism, feed when they reach nutrients, and can die from starvation, injury, or age. Nutrients regenerate during the simulation.
- **Biomes and seasons.** Genesis Zone has balanced resources, Frozen Abyss slows movement and has sparse nutrients, Luminous Forest has the strongest nutrient growth, Toxic Wasteland damages health, and Predator Territory favors movement and concentrates predator founders. Organisms move between these regions through the same movement and collision rules. Seasonal changes, droughts, floods, toxic events, and simulated disease can alter the conditions they face.
- **Neural controllers.** An organism's genome defines a network that turns sensory inputs into actions. Organisms can sense directional food cues and their own energy, health, and hunger. Advanced controllers can also sense nearby predators or prey, temperature, and chemical concentrations. Outputs govern movement, feeding, reproduction attempts, and, for advanced controllers, attacks and signal emission.
- **Predation and signals.** Attacks use a short forward arc, cost energy, and have a cooldown. Armor reduces damage, and a predator can gain energy from a successful kill. Chemical signals spread across a grid and decay. Sending a signal spends energy, and nearby organisms can sense the resulting concentrations.
- **Inheritance, mutation, and species.** Offspring inherit a parent's genome and physical traits. Mutations can change size, speed, sensing, efficiency, armor, thermal tolerance, network weights, or topology. The simulator groups related genomes into computational species and records parentage, ancestry depth, population trends, and extinctions.
- **Observation and controls.** Pause or change simulation speed, pan and zoom, follow a selected organism, and toggle sensor or chemical overlays. The inspector shows an organism's traits, energy, health, lineage, sensory inputs, neural activations, and actions. Population, biome, and genetics panels show how the wider ecosystem is changing. Settings include graphics quality and reduced motion.
- **Creator tools.** Place organisms, predators, nutrients, and obstacles. Change local temperature and nutrient growth, trigger environmental events, or adjust mutation probability. You can also clone an organism, introduce simulated disease, edit supported physical traits, and save its genome to the library.

### Extinction responses

| Mode | What happens |
| --- | --- |
| **Natural** | The simulator lets extinction stand. |
| **Resilience** | When two or fewer organisms remain, it attempts to introduce new founders. |
| **Recovery** | When the population reaches zero, it attempts to restore an earlier populated checkpoint. |
| **Experiment** | When the population reaches zero, it restarts once with the original world configuration and seed. |

## Training Lab

Train neural networks with NEAT on the same simulation engine that runs the Living World. Configure the genome schema, population size, number of generations, episode length, random seed, mutation rates, fitness weights, evaluation arena, and CPU worker count. Fitness can account for survival, food, energy efficiency, reproduction, stressful exposure, exploration, and successful predation.

- **Monitor and control runs.** Follow generation progress and compare fitness, species, and network statistics. Pause, resume, or cancel a run. Checkpoints support resumption from a completed generation, so an interrupted partial generation may be repeated.
- **Inspect learning.** Compare the best initial candidate with the best evolved genome. Explore network topology and review sampled positions and neural activations from evaluation episodes.
- **Reuse controllers.** Import a validated genome JSON, export a champion, or transfer a champion into the active Living World. Organisms saved through the Living World inspector can also appear in the genome library. The Lab supports both legacy and advanced genome schemas.

## Experiments

- **Compare controllers under matched conditions.** Evaluate evolved, random-action, and rule-based controllers on the same seeds. The matched-focal protocol starts each arm with the same background colony policy and varies the selected controller or intervention. Held-out evaluation uses seeds separate from training.
- **Test one change at a time.** Duplicate an experiment arm and change a variable such as nutrient supply, predator fraction, environmental stress, mutation, or chemical communication. Compare per-seed results, summary statistics, paired differences, and bootstrap confidence intervals.
- **Replay a saved ecosystem.** Start two branches from the same checkpoint and preview them side by side. Change the temperature, nutrients, mutation probability, or predator fraction in the alternative branch. Both branches advance for the same number of ticks, and the active ecosystem is available to continue afterward.
- **Keep and share results.** Reopen archived research runs, import or export configurations, and download experiment results as CSV or JSON. Branch comparisons can be exported as JSON.

## Saving and recovery

- **Local world library.** Manually save an ecosystem or use configurable autosave, which defaults to 30 seconds. The library shows each world's name, environment, population, elapsed simulation time, and last save. Worlds can be resumed, renamed, duplicated, deleted with confirmation, or exported and imported as portable files.
- **Deterministic snapshots.** Versioned files preserve organism state, genomes, lineage, resources, biome conditions, the current tick, and random generator state. The backend verifies snapshots before restoring them and tries earlier records if the latest is damaged. SQLite retains four snapshots per saved world. A forced stop can lose changes made after the last successful save.
- **Separate research storage.** Training histories, checkpoints, and experiment results are stored locally as files. Browser display preferences are saved in the browser. Generated worlds, raw research data, and dependencies stay outside the Git repository.

## Architecture

| Layer | Responsibility |
| --- | --- |
| **Python simulation** | Advances the world on fixed ticks with seeded randomness. The same engine also runs headless evaluations. |
| **FastAPI and WebSockets** | Validate commands and stream authoritative simulation state and research progress to the browser. |
| **Next.js, React, and TypeScript** | Provide the World Library, Living World, Training Lab, Experiments, and Settings. PixiJS renders the ecosystem, and Recharts displays research and population data. |
| **SQLAlchemy and SQLite** | Store saved worlds, versioned snapshots, and autosave preferences. |
| **NEAT-Python** | Evolves neural networks in background CPU workers. |

[Architecture and data flow](docs/ARCHITECTURE.md) · [Simulation algorithms](docs/ALGORITHMS.md) · [API reference](docs/API.md)

## Measured results and limitations

In the final three-seed study, the evolved controllers scored **15.146** mean fitness on held-out worlds. The random-action baseline scored **4.648**, and the rule-based baseline scored **17.082**. The communication experiment found no demonstrated fitness benefit under the tested conditions, and the evolved predators recorded zero successful hits in that study.

In the Windows benchmark, live simulation ran at **22.8 ticks/s with 100 organisms** and **6.1 ticks/s with 300**. Median browser rendering was about **122 FPS** at both sizes on the tested hardware. Simulation throughput and display frame rate are measured independently. EvolutionX models simplified digital ecology. Its outputs support comparisons within the simulation, and claims about cooperation or biological realism require separate evidence. [Study design, benchmarks, and test results](docs/VALIDATION.md)

## Screenshots

| View | Desktop | Mobile |
| --- | --- | --- |
| World Library | [Desktop](docs/media/world-library.png) | [Mobile](docs/media/world-library-mobile.png) |
| World configuration | [Desktop](docs/media/world-configuration.png) | [Mobile](docs/media/world-configuration-mobile.png) |
| Living World | [Desktop](docs/media/living-world.png) | [Mobile](docs/media/living-world-mobile.png) |
| Training Lab | [Desktop](docs/media/training-lab.png) | [Mobile](docs/media/training-lab-mobile.png) |
| Experiments | [Desktop](docs/media/experiments.png) | [Mobile](docs/media/experiments-mobile.png) |
| Settings | [Desktop](docs/media/settings.png) | [Mobile](docs/media/settings-mobile.png) |

## Getting started

Follow the [Windows startup guide](STARTUP.md) to install dependencies and start the local frontend and backend. The [verification guide](docs/VALIDATION.md#web-verification) covers tests, benchmarks, and reproducing the research study.
