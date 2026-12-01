from dataclasses import replace
from math import hypot, pi
from random import Random

import pytest

from backend.app.config import WorldConfig
from backend.app.evolution.brain import NeuralPolicy, compile_brain
from backend.app.evolution.genome import OUTPUTS, ConnectionGene, Genome, NodeGene, Traits
from backend.app.evolution.mutation import InnovationRegistry, MutationRates, mutate_genome, random_genome
from backend.app.simulation.creature import Action, Body, Observation
from backend.app.simulation.world import World
from backend.app.training.checkpoints import load_genome, save_genome, write_json


EMPTY = WorldConfig(initial_creatures=0, initial_food=0, food_per_second=0)
NO_MUTATIONS = MutationRates(0, 0, 0, 0)
HAS_FOOD = Observation(0.8, 0, 0, 0, 0.5, 1, 0.5)
NO_FOOD = replace(HAS_FOOD, food_forward=0)


def test_neural_controller_changes_its_actions_with_sensory_input():
    genome = Genome(
        Traits(), (NodeGene(0, -0.4), NodeGene(1, 0), NodeGene(2, -0.4), NodeGene(3, -1)),
        (ConnectionGene(-1, 0, 1, 1), ConnectionGene(-1, 2, 1, 2)),
    )
    brain = NeuralPolicy(genome)
    assert not brain(7, NO_FOOD).feed
    assert brain(7, HAS_FOOD).feed
    assert brain(7, HAS_FOOD).thrust > brain(7, NO_FOOD).thrust

    empty = World(EMPTY)
    fed = World(EMPTY)
    for world in (empty, fed):
        world.spawn_creature(20, 20, genome=genome)
    fed.spawn_food(22, 20)
    empty.step()
    fed.step()
    assert fed.metrics()["food_consumed"] == 1
    assert empty.metrics()["food_consumed"] == 0
    assert fed.snapshot()["creatures"][0]["x"] > empty.snapshot()["creatures"][0]["x"]


def test_traits_have_mechanical_tradeoffs():
    neutral = Body.from_traits(EMPTY, Traits())
    large = Body.from_traits(EMPTY, Traits(size=1.25))
    quick = Body.from_traits(EMPTY, Traits(speed=1.25))
    perceptive = Body.from_traits(EMPTY, Traits(sensing=1.25))
    efficient = Body.from_traits(EMPTY, Traits(efficiency=1.25))
    assert large.radius > neutral.radius and large.capacity > neutral.capacity
    assert large.metabolism > neutral.metabolism and large.max_speed < neutral.max_speed
    assert quick.max_speed > neutral.max_speed and quick.thrust_cost > neutral.thrust_cost
    assert perceptive.sensor_range > neutral.sensor_range and perceptive.metabolism > neutral.metabolism
    assert efficient.metabolism < neutral.metabolism and efficient.acceleration < neutral.acceleration

    genotype = Genome(Traits(), tuple(NodeGene(key, -8) for key in OUTPUTS), ())
    world = World(EMPTY)
    world.spawn_creature(20, 20, genome=genotype)
    world.spawn_creature(60, 20, genome=replace(genotype, traits=Traits(sensing=1.25)))
    world.step()
    first, second = world.snapshot()["creatures"]
    assert second["energy"] < first["energy"]
    assert second["body"]["sensor_range"] > first["body"]["sensor_range"]


def test_reproduction_transfers_energy_and_retains_ancestry_after_parent_death():
    genome = Genome(
        Traits(), tuple(NodeGene(key, 1 if key == 3 else -8) for key in OUTPUTS), (),
    )
    config = replace(
        EMPTY, tick_hz=1, energy_capacity=20, start_energy=20, metabolism=0, thrust_cost=0,
        max_speed=0, max_age_ticks=3, population_limit=2,
    )
    world = World(config, mutation_rates=NO_MUTATIONS)
    parent = world.spawn_creature(20, 20, genome=genome)
    world.step()
    assert world.metrics()["births"] == 0
    world.step()
    assert world.metrics()["births"] == 1
    assert world.metrics()["deepest_ancestry"] == 1
    first, child = world.snapshot()["creatures"]
    assert child["age_ticks"] == 0
    assert world.genome(child["id"]) == world.genome(parent)
    assert first["energy"] == 13 and child["energy"] == 7
    assert hypot(first["x"] - child["x"], first["y"] - child["y"]) > 2 * config.body_radius
    assert world.metrics()["energy"]["living"] == world.metrics()["energy"]["introduced"] == 20
    world.step()
    lineage = world.ancestry(child["id"])
    assert lineage[0]["parent_id"] == parent
    assert lineage[0]["born_tick"] == 2
    assert lineage[1]["died_tick"] == 3
    assert lineage[1]["cause"] == "old_age"


@pytest.mark.parametrize("settings", [{"population_limit": 1}, {"reproduction": False}])
def test_reproduction_obeys_population_limit_and_world_switch(settings):
    genome = Genome(Traits(), tuple(NodeGene(key, 3) for key in OUTPUTS), ())
    config = replace(EMPTY, tick_hz=1, start_energy=45, **settings)
    world = World(config)
    world.spawn_creature(20, 20, genome=genome)
    world.step(5)
    assert world.metrics()["population"] == 1
    assert world.metrics()["births"] == 0


def test_living_world_innovations_align_repeated_splits_and_mutation_is_bounded():
    registry = InnovationRegistry()
    parent = Genome(
        Traits(), tuple(NodeGene(key, 0) for key in OUTPUTS), (registry.connection(-1, 0, 0.5),),
    )
    forced_split = MutationRates(weight=0, trait=0, split=1, connect=0)
    left = mutate_genome(parent, Random(10), registry, forced_split)
    right = mutate_genome(parent, Random(20), registry, forced_split)
    assert left == right
    assert len(left.nodes) == 5 and len(left.connections) == 3
    assert parent.connections[0].enabled and not left.connections[0].enabled
    assert left.connections[0].innovation == parent.connections[0].innovation
    assert len({edge.innovation for edge in left.connections}) == 3

    rng = Random(42)
    registry = InnovationRegistry()
    ancestor = random_genome(rng, registry)
    current = ancestor
    for _ in range(50):
        current = mutate_genome(current, rng, registry, MutationRates(1, 1, 1, 1))
    assert current.traits != ancestor.traits
    assert all(0.75 <= value <= 1.25 for value in current.traits.values())
    assert all(-8 <= gene.weight <= 8 for gene in current.connections)
    assert len(current.nodes) > len(ancestor.nodes)
    assert len(current.connections) > len(ancestor.connections)
    assert len(compile_brain(current).activate(HAS_FOOD.values())) == 4


def test_import_reassigns_conflicting_hidden_ids_and_preserves_model_output(tmp_path):
    nodes = (*tuple(NodeGene(key, 0) for key in OUTPUTS), NodeGene(9, 0))
    first = Genome(Traits(), nodes, (ConnectionGene(-1, 9, 1, 1), ConnectionGene(9, 0, 1, 2)))
    other = Genome(Traits(), nodes, (ConnectionGene(-2, 9, 2, 1), ConnectionGene(9, 2, 1, 2)))
    path = tmp_path / "genome.json"
    save_genome(path, first)
    assert load_genome(path) == first
    world = World(EMPTY)
    a = world.spawn_creature(20, 20, genome=load_genome(path))
    b = world.spawn_creature(30, 20, genome=other)
    c = world.spawn_creature(40, 20, genome=first)
    assert world.genome(a) == world.genome(c)
    assert world.genome(a).nodes[-1].key != world.genome(b).nodes[-1].key
    assert world.genome(a).connections[0].innovation != world.genome(b).connections[0].innovation
    for creature, original in ((a, first), (b, other)):
        actual = compile_brain(world.genome(creature)).activate(HAS_FOOD.values())
        assert actual == compile_brain(original).activate(HAS_FOOD.values())


@pytest.mark.parametrize("invalid", ["schema", "cycle", "duplicate", "trait", "oversize"])
def test_checkpoint_validation_rejects_invalid_data(invalid, tmp_path):
    path = tmp_path / "invalid.json"
    document = random_genome(Random(1), InnovationRegistry()).to_dict()
    if invalid == "schema":
        document["version"] = 2
    elif invalid == "cycle":
        document["connections"].append(
            {"source": 0, "target": 0, "weight": 1, "innovation": 100, "enabled": False}
        )
    elif invalid == "duplicate":
        document["connections"][1]["innovation"] = document["connections"][0]["innovation"]
    elif invalid == "trait":
        document["traits"]["size"] = 1.5
    if invalid == "oversize":
        path.write_bytes(b" " * (256 * 1024 + 1))
    else:
        write_json(path, document)
    with pytest.raises(ValueError):
        load_genome(path)


def test_seeded_priority_does_not_give_lower_ids_permanent_precedence():
    food_winners = set()
    collision_winners = set()
    for seed in range(24):
        still = replace(EMPTY, seed=seed, tick_hz=1, max_speed=0)
        food_world = World(still, policy=lambda _, __: Action(0, 0, True))
        food_world.spawn_creature(20, 20)
        food_world.spawn_creature(24, 20, heading=pi)
        food_world.spawn_food(22, 20)
        food_world.step()
        food_winners.update(item["id"] for item in food_world.snapshot()["creatures"] if item["food_eaten"])

        fast = replace(still, max_speed=100, acceleration=100, drag=0)
        collision_world = World(fast, policy=lambda _, __: Action(1, 0, False))
        collision_world.spawn_creature(20, 20)
        collision_world.spawn_creature(40, 20, heading=pi)
        collision_world.step()
        first, second = collision_world.snapshot()["creatures"]
        assert second["x"] - first["x"] >= 2 * fast.body_radius
        collision_winners.add(1 if first["x"] > 25 else 2)
    assert food_winners == collision_winners == {1, 2}


def test_neural_world_replays_with_continuous_births_and_deaths():
    config = WorldConfig(seed=42, initial_food=500)
    first = World(config, neural=True)
    second = World(config, neural=True)
    first.step(600)
    second.step(250)
    second.step(350)
    assert first.snapshot() == second.snapshot()
    assert first.metrics()["births"] > 0
    assert sum(first.metrics()["deaths"].values()) > 0
