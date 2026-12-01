import argparse
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
import random
from statistics import mean
from time import perf_counter

import neat

from ..evolution.genome import ECOSYSTEM_INPUTS, ECOSYSTEM_OUTPUTS, INPUTS, OUTPUTS, Genome
from .checkpoints import save_genome, write_json
from .evaluator import (
    HOLDOUT_SCENARIOS, TRAIN_SCENARIOS, FitnessWeights, compare, run_episode,
)
from .lab_genome import LabGenome


CONFIG_PATH = Path(__file__).with_name("neat_config.ini")


@dataclass(frozen=True, slots=True)
class TrainingSettings:
    seed: int = 42
    population: int = 36
    generations: int = 24
    episode_ticks: int = 320
    checkpoint_every: int = 6
    fitness: FitnessWeights = FitnessWeights()
    ecosystem: bool = False

    def __post_init__(self) -> None:
        for name, minimum, maximum in (
            ("seed", -(2**63), 2**63 - 1), ("population", 4, 256),
            ("generations", 1, 1000), ("episode_ticks", 1, 10_000),
            ("checkpoint_every", 1, 1000),
        ):
            value = getattr(self, name)
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}]")


def load_config(population: int, ecosystem: bool = False) -> neat.Config:
    config = neat.Config(
        LabGenome, neat.DefaultReproduction, neat.DefaultSpeciesSet,
        neat.DefaultStagnation, str(CONFIG_PATH),
    )
    config.pop_size = population
    if (tuple(config.genome_config.input_keys) != INPUTS
            or tuple(config.genome_config.output_keys) != OUTPUTS):
        raise ValueError("NEAT configuration does not match the portable genome I/O")
    if ecosystem:
        config.genome_config.input_keys = list(ECOSYSTEM_INPUTS)
        config.genome_config.output_keys = list(ECOSYSTEM_OUTPUTS)
        config.genome_config.num_inputs = len(ECOSYSTEM_INPUTS)
        config.genome_config.num_outputs = len(ECOSYSTEM_OUTPUTS)
    return config


class TrainingHistory(neat.reporting.BaseReporter):
    def __init__(self, output: Path | None, checkpoint_every: int) -> None:
        self.output = output
        self.checkpoint_every = checkpoint_every
        self.rows: list[dict] = []
        self.initial_champion: Genome | None = None
        self.champion: Genome | None = None
        self.best_fitness = float("-inf")

    def post_evaluate(self, config, population, species, best_genome: LabGenome) -> None:
        generation = len(self.rows) + 1
        if self.initial_champion is None:
            self.initial_champion = best_genome.portable()
        if best_genome.fitness > self.best_fitness:
            self.best_fitness = best_genome.fitness
            self.champion = best_genome.portable()
        self.rows.append({
            "generation": generation,
            "genomes_evaluated": len(population),
            "species": len(species.species),
            "mean_fitness": mean(genome.fitness for genome in population.values()),
            "best_fitness": best_genome.fitness,
            "best_so_far": self.best_fitness,
            "champion_nodes": len(best_genome.nodes),
            "champion_enabled_connections": sum(
                gene.enabled for gene in best_genome.connections.values()
            ),
        })
        if self.output is not None and generation % self.checkpoint_every == 0:
            save_genome(self.output / "checkpoints" / f"generation-{generation:04}.json", self.champion)


def train(settings: TrainingSettings, output: Path | None = None) -> dict:
    if output is not None:
        output.mkdir(parents=True, exist_ok=False)
    config = load_config(settings.population, settings.ecosystem)
    history = TrainingHistory(output, settings.checkpoint_every)

    def evaluate_generation(genomes, _config) -> None:
        for _, candidate in genomes:
            genome = candidate.portable()
            candidate.fitness = mean(
                run_episode(
                    scenario, settings.episode_ticks, settings.fitness, genome=genome
                ).fitness
                for scenario in TRAIN_SCENARIOS
            )

    # NEAT-Python 2.0 seeds Python's process-global random generator. Restore
    # the caller's state so that training does not perturb surrounding code.
    random_state = random.getstate()
    start = perf_counter()
    try:
        population = neat.Population(config, seed=settings.seed)
        population.add_reporter(history)
        population.run(evaluate_generation, settings.generations)
    finally:
        random.setstate(random_state)
    training_seconds = perf_counter() - start
    champion, initial = history.champion, history.initial_champion
    if champion is None or initial is None:
        raise RuntimeError("NEAT did not evaluate a generation")
    evaluation = compare(champion, settings.episode_ticks, settings.fitness, initial_champion=initial)
    report = {
        "version": 1,
        "neat_python": version("neat-python"),
        "settings": asdict(settings),
        "neat_config": CONFIG_PATH.read_text(encoding="utf-8"),
        "training_scenarios": [asdict(scenario) for scenario in TRAIN_SCENARIOS],
        "heldout_scenarios": [asdict(scenario) for scenario in HOLDOUT_SCENARIOS],
        "training_seconds": training_seconds,
        "training": history.rows,
        "evaluation": evaluation,
    }
    if output is not None:
        save_genome(output / "champion.json", champion)
        save_genome(output / "initial-champion.json", initial)
        write_json(output / "results.json", report)
    return report


def main() -> None:
    defaults = TrainingSettings()
    parser = argparse.ArgumentParser(description="Train EvolutionX agents with headless NEAT.")
    parser.add_argument("--seed", type=int, default=defaults.seed)
    parser.add_argument("--population", type=int, default=defaults.population)
    parser.add_argument("--generations", type=int, default=defaults.generations)
    parser.add_argument("--episode-ticks", type=int, default=defaults.episode_ticks)
    parser.add_argument("--checkpoint-every", type=int, default=defaults.checkpoint_every)
    parser.add_argument("--fitness-survival", type=float, default=defaults.fitness.survival)
    parser.add_argument("--fitness-food", type=float, default=defaults.fitness.food)
    parser.add_argument("--fitness-energy", type=float, default=defaults.fitness.energy)
    parser.add_argument("--output", type=Path, help="New directory for results and genome checkpoints.")
    parser.add_argument("--ecosystem", action="store_true", help="Use version-2 genomes and biome mechanics.")
    args = parser.parse_args()
    try:
        output = args.output or Path(f"experiments/results/run-{args.seed}")
        settings = TrainingSettings(
            seed=args.seed, population=args.population, generations=args.generations,
            episode_ticks=args.episode_ticks, checkpoint_every=args.checkpoint_every,
            fitness=FitnessWeights(args.fitness_survival, args.fitness_food, args.fitness_energy),
            ecosystem=args.ecosystem,
        )
        report = train(settings, output)
    except (ValueError, FileExistsError) as error:
        parser.error(str(error))
    for row in report["training"]:
        print(f"Generation {row['generation']:02}  best {row['best_fitness']:.3f}"
              f"  mean {row['mean_fitness']:.3f}  species {row['species']}")
    for name, result in report["evaluation"].items():
        print(f"{name:24}  held-out mean fitness {result['mean_fitness']:.3f}"
              f"  survived {result['survived']}/{len(result['episodes'])}")
    print(f"Training took {report['training_seconds']:.2f} seconds. Results saved to {output}.")


if __name__ == "__main__":
    main()
