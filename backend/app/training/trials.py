from math import ceil, tau
from random import Random
from statistics import mean

from ..config import WorldConfig
from ..evolution.genome import Genome
from ..evolution.mutation import MutationRates
from ..schemas.research import Arena, Weights
from ..simulation.creature import Action
from ..simulation.world import World


def fitness_components(episode: dict) -> dict:
    acquired, spent = episode["acquired"], episode["energy_spent"]
    return {
        "survival": episode["age_ticks"] / episode["ticks"],
        "food": min(1, episode["food"] / 12),
        "efficiency": acquired / (acquired + spent) if acquired else 0.0,
        "reproduction": min(1, episode["offspring"] / 3),
        "adaptation": episode["healthy_stress_ticks"] / episode["ticks"],
        "exploration": min(1, max(0, episode["occupied_cells"] - 1) / 20),
        "predation": min(1, episode["kills"] / 3),
    }


def score(components: dict, weights: Weights) -> float:
    return sum(weights.model_dump()[name] * value for name, value in components.items())


class Baseline:
    """Explicit stochastic or cue-following controls for matched trials."""

    def __init__(self, name: str, seed: int) -> None:
        self.name = name
        self.rng = Random(seed ^ 0x1F83D9AB)

    def __call__(self, creature_id, obs) -> Action:
        if self.name == "random":
            return Action(self.rng.random(), self.rng.uniform(-1, 1), bool(self.rng.getrandbits(1)),
                          self.rng.random() < 0.2, self.rng.random() < 0.25)
        foods = (obs.food_forward, obs.food_left, obs.food_right, obs.food_rear)
        direction = max(range(4), key=foods.__getitem__)
        if obs.prey_forward > 0.7 and obs.predator_near == 0:
            return Action(0.72, 0.0, True, obs.energy >= 0.78, True)
        turn = (0.0, 1.0, -1.0, 1.0)[direction] if max(foods) else 0.22
        return Action(0.8 if direction == 0 else 0.36, turn, True, obs.energy >= 0.78)


def placement(seed: int, count: int, width: float, height: float):
    rng = Random(seed ^ 0x74B1C3)
    positions = []
    for _ in range(count):
        for _ in range(500):
            x, y = rng.uniform(5, width - 5), rng.uniform(5, height - 5)
            if all((x - px)**2 + (y - py)**2 >= 36 for px, py, _ in positions):
                positions.append((x, y, rng.random() * tau))
                break
        else:
            raise ValueError("Unable to place the experimental colony")
    return positions


def trial(
    seed: int, ticks: int, arena: Arena, weights: Weights, policy: str,
    genome: Genome | None = None, *, checkpoint=None, trace: bool = False,
) -> dict:
    advanced = arena.layout != "legacy"
    config = WorldConfig(
        width=112, height=84, tick_hz=20, seed=seed, initial_creatures=0,
        initial_food=round(40 * arena.resources), food_per_second=round(4 * arena.resources),
        food_limit=180, population_limit=max(20, arena.population + 12), start_energy=14,
        food_energy=7, energy_capacity=36, metabolism=0.78, thrust_cost=0.48,
        sensor_range=29, starvation_damage=0.60, max_age_ticks=max(3600, ticks + 1),
    )
    trial_policy = Baseline(policy, seed)
    if arena.protocol == "matched_focal":
        background = Baseline("rule", seed ^ 0xC21)

        def controller(creature_id, observation):
            return (trial_policy if creature_id == 1 else background)(creature_id, observation)
    else:
        controller = trial_policy

    world = World(
        config, policy=controller, ecosystem=advanced, communication=arena.communication,
        biome=arena.layout if arena.layout not in ("multi", "legacy") else None,
        mutation_rates=MutationRates(weight=arena.mutation, trait=arena.mutation),
    )
    if advanced and arena.stress:
        for biome in world.ecosystem.snapshot()["regions"]:
            world.ecosystem.tune(biome["id"], min(48, biome["base_temperature"] + 18 * arena.stress),
                                 biome["base_nutrients"] * (1 - 0.54 * arena.stress))
    predators = round((arena.population - 1) * arena.predators)
    for index, (x, y, heading) in enumerate(placement(seed, arena.population, config.width, config.height)):
        predator = (arena.focal == "predator" if index == 0 else index <= predators) and advanced
        if arena.protocol == "legacy_colony" or index == 0:
            world.spawn_creature(x, y, heading=heading, genome=genome, predator=predator)
        else:
            world.spawn_creature(x, y, heading=heading, predator=predator)
    focal = world.specimen(1)
    cells = {(int(focal.x / 11), int(focal.y / 11))}
    healthy_stress = 0.0
    timeline, activation_frames = [], []
    for index in range(ticks):
        if checkpoint and index % 10 == 0:
            checkpoint()
        prior_age = focal.age_ticks
        world.step()
        if focal.age_ticks > prior_age:
            cells.add((int(focal.x / 11), int(focal.y / 11)))
            if advanced:
                condition = world.ecosystem.conditions[focal.region]
                if abs(condition.temperature - 22) >= 10 or condition.toxicity >= 0.2:
                    healthy_stress += focal.health
        if index % config.tick_hz == config.tick_hz - 1 or index == ticks - 1:
            metrics = world.metrics()
            timeline.append({
                "tick": world.tick, "population": metrics["population"],
                "species": len(world.species.snapshot()["active"]) if world.species else None,
                "births": metrics["births"], "predation": metrics.get("ecology", {}).get("predations", 0),
            })
        if trace and genome and len(activation_frames) < 12 and index % max(1, ceil(ticks / 12)) == 0:
            try:
                detail = world.inspect(1)
            except KeyError:
                continue
            frame = world.render_state()
            activation_frames.append({
                "tick": world.tick, "values": detail["activations"],
                "arena": {"width": config.width, "height": config.height, "creatures": frame["creatures"],
                          "food": frame["food"]},
            })
    metrics = world.metrics()
    row = {
        "seed": seed, "ticks": ticks, "age_ticks": focal.age_ticks,
        "survived": world.ancestry(1)[0]["died_tick"] is None, "food": focal.food_eaten,
        "acquired": focal.acquired, "energy_spent": focal.spent, "offspring": focal.offspring,
        "healthy_stress_ticks": healthy_stress, "occupied_cells": len(cells), "kills": focal.kills,
        "attack_attempts": focal.attack_attempts, "attack_hits": focal.attack_hits,
        "emissions": focal.emissions, "population": metrics["population"], "timeline": timeline,
        "species": timeline[-1]["species"], "colony_births": metrics["births"],
        "colony_kills": metrics.get("ecology", {}).get("predations", 0),
    }
    row["components"] = fitness_components(row)
    row["fitness"] = score(row["components"], weights)
    row["efficiency"] = row["components"]["efficiency"]
    if trace:
        row["activations"] = activation_frames
    return row


def fitness_seeds(seed: int, count: int) -> list[int]:
    rng = Random(seed ^ 0x6371A)
    return rng.sample(range(1_000_000, 2_000_000), count)
