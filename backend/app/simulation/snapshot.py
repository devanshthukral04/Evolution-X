"""Versioned, data-only snapshots. Rebuild indexes and compiled brains on load."""

import json
from collections import Counter, deque
from dataclasses import asdict, replace
from math import isfinite
from random import Random

from ..config import WorldConfig
from ..evolution.brain import NeuralPolicy
from ..evolution.genome import Genome
from ..evolution.lineage import LineageRecord
from ..evolution.mutation import MutationRates
from ..evolution.species import Species
from ..training.baselines import RandomActionBaseline, RuleBasedForager
from .creature import Action, Creature, Observation
from .ecosystem import BIOME_IDS, EVENTS, Conditions, Hazard
from .physics import Circle
from .resources import Food
from .world import World


VERSION = 1
MAX_BYTES = 48 * 1024 * 1024
COUNTERS = (
    "_births", "_deepest_ancestry", "_next_id", "_food_credit", "_food_consumed",
    "_ecological_food_credit", "_energy_introduced", "_energy_gained",
    "_energy_spent", "_energy_discarded", "_energy_at_death", "_max_creature_radius",
)
RNGS = ("_rng", "_priority_rng", "_genetic_rng")


def dump(world: World) -> dict:
    if type(world._policy) not in (RandomActionBaseline, RuleBasedForager):
        raise ValueError("This policy cannot be saved as a world snapshot")
    ecology = world.ecosystem
    innovations = world._innovations
    return {
        "version": VERSION, "config": asdict(world.config), "tick": world.tick,
        "policy": ("random" if type(world._policy) is RandomActionBaseline else "rule"),
        "policy_rng": world._policy._rng.getstate() if type(world._policy) is RandomActionBaseline else None,
        "rng": {name: getattr(world, name).getstate() for name in RNGS},
        "neural": world._neural_founders, "communication": world.communication,
        "mutation": asdict(world._mutation_rates),
        "counters": {name: getattr(world, name) for name in COUNTERS},
        "deaths": world._deaths.copy(), "ecology_counts": world._ecology_counts.copy(),
        "population_history": list(world.population_history), "mutation_history": list(world.mutation_history),
        "creatures": [{**asdict(c), "genome": c.genome.to_dict() if c.genome else None}
                      for c in world._creatures.values()],
        "creature_order": [key for bucket in world._creature_index._cells.values() for key in bucket],
        "food": [asdict(f) for f in world._foods], "next_food": world._foods._next_id,
        "obstacles": [asdict(o) for o in world._obstacles],
        "lineage": [asdict(record) for record in world._lineage.values()],
        "innovations": {
            "edges": [[*edge, key] for edge, key in innovations._edges.items()],
            "splits": list(innovations._splits.items()), "next_node": innovations._next_node,
            "imports": [[source.to_dict(), target.to_dict()] for source, target in innovations._imports.items()],
        },
        "ecology": None if ecology is None else {
            "tick": ecology.tick, "main_biome": ecology.single_biome, "season": ecology.season,
            "rng": ecology.rng.getstate(), "next_hazard": ecology.next_hazard,
            "chemicals": ecology.field.values.copy(),
            "conditions": {key: asdict(value) for key, value in ecology.conditions.items()},
            "overrides": ecology.overrides.copy(), "hazards": [asdict(h) for h in ecology.hazards.values()],
            "events": list(ecology.events),
        },
        "species": None if world.species is None else {
            "rows": [{**asdict(item), "genome": item.genome.to_dict()} for item in world.species.species.values()],
            "events": list(world.species.events), "history": list(world.species.history),
        },
    }


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("Invalid world snapshot data")


def _restore_rng(rng: Random, state) -> None:
    version, values, cached = state
    _require(version == 3 and len(values) == 625 and
             all(type(value) is int and 0 <= value < 2**32 for value in values) and
             0 <= values[-1] <= 624 and (cached is None or _real(cached)))
    rng.setstate((version, tuple(values), cached))


def _real(value) -> bool:
    return type(value) in (int, float) and isfinite(value)


def encode(document: dict) -> bytes:
    blob = json.dumps(document, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode()
    if len(blob) > MAX_BYTES:
        raise ValueError("World snapshot exceeds the local storage limit")
    return blob


def restore(document: dict) -> World:
    if document.get("version") != VERSION:
        raise ValueError("Unsupported world snapshot version")
    cfg = WorldConfig(**document["config"])
    tick = document["tick"]
    _require(type(tick) is int and tick >= 0 and type(document["neural"]) is bool
             and type(document["communication"]) is bool)
    ecology = document["ecology"]
    policy = document["policy"]
    _require(policy in ("random", "rule"))
    world = World(
        replace(cfg, initial_creatures=0, initial_food=0),
        obstacles=tuple(Circle(**row) for row in document["obstacles"]),
        neural=document["neural"], ecosystem=ecology is not None,
        communication=document["communication"], mutation_rates=MutationRates(**document["mutation"]),
        policy=RuleBasedForager() if policy == "rule" else None,
    )
    world.config, world.tick = cfg, tick
    for name in RNGS:
        _restore_rng(getattr(world, name), document["rng"][name])
    if policy == "random":
        _restore_rng(world._policy._rng, document["policy_rng"])
    counters = document["counters"]
    for name in COUNTERS:
        value = counters[name]
        _require(_real(value) and value >= 0)
        if name in {"_births", "_deepest_ancestry", "_next_id", "_food_credit", "_food_consumed"}:
            _require(type(value) is int)
        setattr(world, name, value)
    for target, key in ((world._deaths, "deaths"), (world._ecology_counts, "ecology_counts")):
        values = document[key]
        _require(values.keys() == target.keys() and all(type(v) is int and v >= 0 for v in values.values()))
        target.update(values)
    for row in document.get("population_history", []):
        _require(set(row) == {"tick", "population", "births", "deaths"}
                 and all(type(v) is int and v >= 0 for v in row.values()) and row["tick"] <= tick)
        world.population_history.append(row)
    for row in document.get("mutation_history", []):
        _require(all(type(row[key]) is int and row[key] >= 0 for key in ("tick", "parent", "offspring"))
                 and all(type(row[key]) is bool for key in ("physical", "structural", "genome_changed")))
        world.mutation_history.append(row)

    for row in document["lineage"]:
        record = LineageRecord(**row)
        _require(type(record.creature_id) is int and 0 < record.creature_id < world._next_id
                 and record.creature_id not in world._lineage and 0 <= record.born_tick <= tick
                 and type(record.born_tick) is int and type(record.depth) is int and record.depth >= 0
                 and (record.died_tick is None or type(record.died_tick) is int and record.born_tick <= record.died_tick <= tick)
                 and (record.parent_id is None or type(record.parent_id) is int and record.parent_id in world._lineage))
        world._lineage[record.creature_id] = record
    _require(len(document["creatures"]) <= cfg.population_limit and len(document["food"]) <= cfg.food_limit)
    for row in document["creatures"]:
        genome = Genome.from_dict(row["genome"]) if row["genome"] is not None else None
        body = world._body(genome)
        _require(row["body"] == asdict(body))
        observation = Observation(**row["last_observation"]) if row["last_observation"] is not None else None
        action = Action(**row["last_action"]) if row["last_action"] is not None else None
        creature = Creature(**{**row, "body": body, "genome": genome,
                               "last_observation": observation, "last_action": action})
        _require(type(creature.id) is int and creature.id not in world._creatures
                 and creature.id in world._lineage and world._lineage[creature.id].died_tick is None
                 and 0 <= creature.energy <= body.capacity and 0 < creature.health <= 1
                 and type(creature.predator) is bool and isinstance(creature.origin, str) and len(creature.origin) <= 80
                 and creature.region in (BIOME_IDS if ecology else ("",))
                 and all(_real(v) for v in (creature.x, creature.y, creature.heading, creature.speed,
                                            creature.energy, creature.health, creature.acquired, creature.spent))
                 and all(type(v) is int and v >= 0 for v in (creature.age_ticks, creature.food_eaten,
                     creature.next_birth_age, creature.attack_ready, creature.infection_until, creature.infectious_at,
                     creature.immune_until, creature.species, creature.offspring, creature.kills,
                     creature.attack_attempts, creature.attack_hits, creature.emissions))
                 and (observation is None or all(_real(v) and 0 <= v <= 1 for v in observation.values(2))))
        world._validate_position(creature.x, creature.y, body.radius)
        world._creatures[creature.id] = creature
        if genome:
            brain = world._brains[creature.id] = NeuralPolicy(genome)
            if observation:
                brain(creature.id, observation)
    order = document["creature_order"]
    _require(len(order) == len(world._creatures) and set(order) == world._creatures.keys())
    for key in order:
        creature = world._creatures[key]
        world._creature_index.add(key, creature.x, creature.y)
    for row in document["food"]:
        item = Food(**row)
        _require(type(item.id) is int and 0 < item.id < document["next_food"]
                 and item.id not in world._foods._items and _real(item.energy) and item.energy > 0)
        world._validate_position(item.x, item.y, cfg.food_radius)
        world._foods._items[item.id] = item
        world._foods._index.add(item.id, item.x, item.y)
    _require(type(document["next_food"]) is int and document["next_food"] > 0)
    world._foods._next_id = document["next_food"]

    innovations = document["innovations"]
    registry = world._innovations
    registry._edges = {(a, b): key for a, b, key in innovations["edges"]}
    _require(list(registry._edges.values()) == list(range(1, len(registry._edges) + 1)))
    registry._splits = dict(innovations["splits"])
    registry._next_node = innovations["next_node"]
    _require(type(registry._next_node) is int and registry._next_node >= 4)
    registry._imports = {Genome.from_dict(a): Genome.from_dict(b) for a, b in innovations["imports"]}

    if world.ecosystem:
        _require(ecology["tick"] == tick and ecology["main_biome"] in (None, *BIOME_IDS)
                 and ecology["season"] in world.ecosystem.season_names)
        state = world.ecosystem
        state.tick, state.single_biome, state.season = tick, ecology["main_biome"], ecology["season"]
        state.next_hazard = ecology["next_hazard"]
        _require(type(state.next_hazard) is int and state.next_hazard > tick)
        _restore_rng(state.rng, ecology["rng"])
        cells = ecology["chemicals"]
        _require(len(cells) == len(state.field.values) and all(_real(v) and 0 <= v <= 1 for v in cells))
        state.field.values = cells.copy()
        state.conditions = {key: Conditions(**row) for key, row in ecology["conditions"].items()}
        _require(state.conditions.keys() == set(BIOME_IDS) and all(
            all(_real(v) for v in asdict(condition).values()) and condition.movement > 0
            and 0 <= condition.nutrients <= 3 and 0 <= condition.toxicity <= 1 and 0 <= condition.washout <= 1
            for condition in state.conditions.values()))
        for region, (temperature, nutrients) in ecology["overrides"].items():
            _require(region in BIOME_IDS and -16 <= temperature <= 48 and 0 <= nutrients <= 2)
            state.overrides[region] = temperature, nutrients
        for row in ecology["hazards"]:
            h = Hazard(**row)
            _require(h.kind in EVENTS and h.region in BIOME_IDS and h.ends > tick and 0.1 <= h.intensity <= 1)
            state.hazards[h.kind, h.region] = h
        state.events = deque(ecology["events"], maxlen=24)
        species = document["species"]
        population = Counter(c.species for c in world._creatures.values() if c.species)
        for row in species["rows"]:
            item = Species(**{**row, "genome": Genome.from_dict(row["genome"])})
            _require(item.id == len(world.species.species) + 1 and item.population == population.pop(item.id, 0))
            world.species.species[item.id] = item
        _require(not population)
        world.species.events.extend(species["events"])
        world.species.history.extend({**row, "populations": {int(k): v for k, v in row["populations"].items()}}
                                     for row in species["history"])
    return world
