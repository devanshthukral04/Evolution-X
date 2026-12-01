import argparse
from dataclasses import asdict, dataclass, replace
import json
from math import tau
from pathlib import Path
from random import Random
from statistics import mean, stdev

from ..config import WorldConfig
from ..evolution.genome import Genome, Traits, number_in_range
from ..simulation.creature import Policy
from ..simulation.physics import Circle
from ..simulation.world import World
from .baselines import RandomActionBaseline, RuleBasedForager
from .checkpoints import load_genome, write_json


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    config: WorldConfig
    obstacles: tuple[Circle, ...] = ()


@dataclass(frozen=True, slots=True)
class FitnessWeights:
    survival: float = 10.0
    food: float = 3.0
    energy: float = 2.0

    def __post_init__(self) -> None:
        weights = (self.survival, self.food, self.energy)
        if not all(number_in_range(weight, 0, 1000) for weight in weights) or not any(weights):
            raise ValueError("fitness weights must be in [0, 1000] with at least one positive weight")


@dataclass(frozen=True, slots=True)
class EpisodeResult:
    scenario: str
    seed: int
    age_ticks: int
    survived: bool
    food_consumed: int
    ending_energy_fraction: float
    fitness: float


TRAIN_ARENA = WorldConfig(
    width=120, height=90, tick_hz=20, initial_creatures=0, initial_food=32,
    start_energy=10, food_per_second=2, food_energy=7, sensor_range=28,
    metabolism=1.0, starvation_damage=0.75, reproduction=False,
)
TRAIN_SCENARIOS = tuple(
    Scenario("training arena", replace(TRAIN_ARENA, seed=seed)) for seed in (101, 107, 113)
)
HOLDOUT_SCENARIOS = (
    *(
        Scenario(
            "sparse basin",
            replace(TRAIN_ARENA, seed=seed, width=140, height=105,
                    initial_food=22, food_per_second=1, food_energy=8),
        )
        for seed in (2003, 2011, 2017, 2027, 2029, 2039)
    ),
    *(
        Scenario(
            "obstructed garden",
            replace(TRAIN_ARENA, seed=seed, width=110, height=100,
                    initial_food=39, food_per_second=3, food_energy=6, drag=1.6),
            (Circle(33, 43, 9), Circle(77, 58, 11), Circle(48, 77, 7)),
        )
        for seed in (2053, 2063, 2069, 2081, 2083, 2087)
    ),
)


def run_episode(
    scenario: Scenario, ticks: int, weights: FitnessWeights, *,
    genome: Genome | None = None, policy: Policy | None = None, ecosystem: bool = False,
) -> EpisodeResult:
    config = scenario.config
    if config.initial_creatures != 0 or config.reproduction:
        raise ValueError("evaluation scenarios must start empty and disable reproduction")
    if ticks < 1:
        raise ValueError("evaluation requires at least one tick")
    world = World(config, obstacles=scenario.obstacles, policy=policy,
                  ecosystem=ecosystem or bool(genome and genome.version == 2))
    heading = Random(config.seed ^ 0x510E527FADE682D1).random() * tau
    y = config.height / 4 if world.ecosystem else config.height / 2
    creature_id = world.spawn_creature(config.width / 2, y,
                                       heading=heading, genome=genome)
    world.step(ticks)
    metrics = world.metrics()
    death_tick = world.ancestry(creature_id)[0]["died_tick"]
    age = ticks if death_tick is None else death_tick
    capacity = config.energy_capacity if genome is None else config.energy_capacity * genome.traits.size**2
    energy_fraction = (metrics["mean_energy"] or 0) / capacity
    food = metrics["food_consumed"]
    fitness = weights.survival * age / ticks + weights.food * food + weights.energy * energy_fraction
    return EpisodeResult(scenario.name, config.seed, age, death_tick is None, food, energy_fraction, fitness)


def compare(
    champion: Genome, ticks: int, weights: FitnessWeights, *,
    initial_champion: Genome | None = None, scenarios: tuple[Scenario, ...] = HOLDOUT_SCENARIOS,
) -> dict:
    if not scenarios:
        raise ValueError("comparison requires at least one evaluation scenario")
    neutral_genome = replace(champion, traits=Traits())
    neural_agents = {"evolved": champion, "evolved_neutral_traits": neutral_genome}
    if initial_champion is not None:
        neural_agents = {"initial_champion": initial_champion, **neural_agents}
    results: dict[str, list[EpisodeResult]] = {
        name: [] for name in ("random_action", "rule_based", *neural_agents)
    }
    for scenario in scenarios:
        ecosystem = champion.version == 2
        results["random_action"].append(run_episode(
            scenario, ticks, weights, ecosystem=ecosystem,
            policy=RandomActionBaseline(scenario.config.seed ^ 0x1F83D9ABFB41BD6B)
        ))
        results["rule_based"].append(run_episode(scenario, ticks, weights, ecosystem=ecosystem,
                                                 policy=RuleBasedForager()))
        for name, genome in neural_agents.items():
            results[name].append(run_episode(scenario, ticks, weights, genome=genome, ecosystem=ecosystem))

    groups = {}
    for name, episodes in results.items():
        fitness = [episode.fitness for episode in episodes]
        paired = [evolved.fitness - episode.fitness
                  for evolved, episode in zip(results["evolved"], episodes)]
        groups[name] = {
            "mean_fitness": mean(fitness),
            "fitness_sample_sd": stdev(fitness) if len(fitness) > 1 else None,
            "mean_food": mean(episode.food_consumed for episode in episodes),
            "mean_survival_ticks": mean(episode.age_ticks for episode in episodes),
            "survived": sum(episode.survived for episode in episodes),
            "paired_evolved_minus_agent_mean": mean(paired),
            "paired_evolved_minus_agent_sample_sd": stdev(paired) if len(paired) > 1 else None,
            "evolved_wins": sum(delta > 0 for delta in paired),
            "evolved_ties": sum(delta == 0 for delta in paired),
            "evolved_losses": sum(delta < 0 for delta in paired),
            "episodes": [asdict(episode) for episode in episodes],
        }
    return groups


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a portable genome on held-out worlds.")
    parser.add_argument("--genome", type=Path, required=True)
    parser.add_argument("--initial-champion", type=Path)
    parser.add_argument("--episode-ticks", type=int, default=320)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 1 <= args.episode_ticks <= 10_000:
        parser.error("--episode-ticks must be in [1, 10000]")
    try:
        champion = load_genome(args.genome)
        initial = load_genome(args.initial_champion) if args.initial_champion else None
        weights = FitnessWeights()
        report = {
            "version": 1,
            "episode_ticks": args.episode_ticks,
            "fitness": asdict(weights),
            "heldout_scenarios": [asdict(scenario) for scenario in HOLDOUT_SCENARIOS],
            "evaluation": compare(champion, args.episode_ticks, weights, initial_champion=initial),
        }
        if args.output is not None:
            if args.output.exists():
                raise FileExistsError(f"evaluation output already exists: {args.output}")
            write_json(args.output, report)
        else:
            print(json.dumps(report, indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
