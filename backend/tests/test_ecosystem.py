from dataclasses import replace
from random import Random

import pytest

from backend.app.config import WorldConfig
from backend.app.evolution.brain import NeuralPolicy, compile_brain
from backend.app.evolution.genome import ConnectionGene, Genome, NodeGene, Traits
from backend.app.evolution.mutation import InnovationRegistry, random_genome, upgrade_genome
from backend.app.evolution.species import SpeciesTracker
from backend.app.simulation.creature import Action, Observation
from backend.app.simulation.ecosystem import ChemicalField, Ecosystem
from backend.app.simulation.world import World
from backend.app.training.checkpoints import load_genome
from backend.app.training.trainer import TrainingSettings, train


EMPTY = WorldConfig(
    width=120, height=90, tick_hz=10, initial_creatures=0, initial_food=0, food_per_second=0,
    metabolism=0, thrust_cost=0, acceleration=0, reproduction=False, max_age_ticks=1000,
)


def test_v1_checkpoint_upgrade_keeps_original_phenotype_even_with_hidden_keys():
    old = Genome(
        Traits(), tuple(NodeGene(key, 0.2 * key) for key in range(6)),
        (ConnectionGene(-1, 4, 0.7, 1), ConnectionGene(4, 5, 0.2, 2),
         ConnectionGene(5, 0, 0.9, 3)),
    )
    new = upgrade_genome(old)
    observation = Observation(0.8, 0.1, 0.3, 0.5, 0.8, 1, 0.2, chemical=0.9)
    assert new.version == 2 and len(new.nodes) == 8
    assert compile_brain(new).activate(observation.values(2)) == [
        *compile_brain(old).activate(observation.values()), 0, 0,
    ]
    assert NeuralPolicy(new)(1, observation) == NeuralPolicy(old)(1, observation)
    assert Genome.from_dict(new.to_dict()) == new


def test_combat_requires_neural_attack_and_respects_cooldown_and_energy_accounting():
    hunter = Genome(Traits(), tuple(NodeGene(key, 1 if key == 4 else 0) for key in range(6)), (), 2)
    world = World(EMPTY, ecosystem=True)
    predator = world.spawn_creature(52, 22, genome=hunter, predator=True)
    prey = world.spawn_creature(58, 22)
    world.step()
    assert world.inspect(predator)["last_action"]["attack"]
    assert world.inspect(prey)["last_observation"]["predator_near"] > 0
    assert world.inspect(prey)["health"] == pytest.approx(0.6)
    assert world.inspect(predator)["energy"] == pytest.approx(18 - 1.35)
    world.step(5)
    assert world.metrics()["ecology"]["attacks"] == 1
    world.step(7)
    assert world.ancestry(prey)[0]["cause"] == "predation"
    assert world.metrics()["ecology"]["predations"] == 1
    assert world.inspect(predator)["energy"] > 18
    ledger = world.metrics()["energy"]
    assert ledger["introduced"] + ledger["gained"] == pytest.approx(
        ledger["spent"] + ledger["removed_on_death"] + ledger["living"]
    )


def test_armor_increases_hit_survival_and_slows_the_body():
    config = replace(EMPTY, max_speed=20)
    world = World(config, ecosystem=True, policy=lambda key, _: Action(0, 0, False, attack=key == 1))
    world.spawn_creature(50, 20, predator=True)
    v2 = Genome(Traits(armor=1.25), tuple(NodeGene(key, 0) for key in range(6)), (), 2)
    armored = world.spawn_creature(55, 20, genome=v2)
    world.step()
    assert world.inspect(armored)["health"] > 0.6
    assert world.inspect(armored)["body"]["max_speed"] < config.max_speed


def test_chemical_field_diffuses_decays_and_drives_a_real_neural_output():
    field = ChemicalField(120, 84)
    field.emit(12.5, 9, 0.8)
    field.advance(0.2)
    assert 0 < field.sample(17.5, 9) < field.sample(12.5, 9) < 0.8
    assert sum(field.values) < 0.8
    genome = Genome(Traits(), tuple(NodeGene(key, 0) for key in range(6)),
                    (ConnectionGene(-13, 5, 1, 1),), 2)
    world = World(EMPTY, ecosystem=True)
    creature = world.spawn_creature(55, 20, genome=genome)
    world.step()
    assert world.inspect(creature)["last_action"]["signal"] == 0
    world.ecosystem.field.emit(55, 20, 0.45)
    world.step()
    detail = world.inspect(creature)
    assert detail["last_action"]["signal"] > 0
    assert detail["energy"] < EMPTY.start_energy
    assert world.metrics()["ecology"]["signals"] == 1


def test_disease_transmission_recovery_and_immunity():
    world = World(EMPTY, ecosystem=True)
    first = world.spawn_creature(50, 20)
    second = world.spawn_creature(56, 20)
    world.introduce_disease(first)
    world.step(80)
    assert world.metrics()["ecology"]["infections"] == 2
    assert world.inspect(second)["infected"]
    world.step()
    assert not world.inspect(first)["infected"]
    assert world.metrics()["ecology"]["recoveries"] == 1
    with pytest.raises(ValueError, match="immune"):
        world.introduce_disease(first)


def test_biome_conditions_seasons_events_and_migration():
    env = Ecosystem(120, 90, 10, 42)
    assert len({env.region_at(*point) for point in ((10, 10), (55, 10), (100, 10), (10, 70), (90, 70))}) == 5
    assert env.conditions["frozen"].movement < env.conditions["genesis"].movement
    assert env.conditions["luminous"].nutrients > env.conditions["frozen"].nutrients
    assert env.conditions["toxic"].toxicity > 0
    env.trigger("drought", "genesis", 2, 1, "creator")
    env.trigger("flood", "luminous", 2, 1, "creator")
    env.trigger("toxic", "predator", 2, 1, "creator")
    assert env.conditions["genesis"].nutrients < 0.2
    assert env.conditions["luminous"].washout > 0
    assert env.conditions["predator"].toxicity > 0
    env.update(20)
    assert not env.hazards
    assert env.conditions["genesis"].nutrients > 1
    env.update(240)
    assert env.season == "Summer"
    assert env.conditions["genesis"].temperature == 29

    world = World(replace(EMPTY, acceleration=40), ecosystem=True,
                  policy=lambda _, __: Action(1, 0, False))
    creature = world.spawn_creature(39, 22)
    world.step(10)
    assert world.inspect(creature)["region"] == "genesis"
    assert world.metrics()["ecology"]["migrations"] == 1


def test_flood_depletes_nutrients_and_regeneration_varies_by_biome():
    world = World(replace(EMPTY, initial_food=0, food_per_second=25), ecosystem=True)
    for index in range(25):
        world.spawn_food(5 + index, 8)
    world.ecosystem.trigger("flood", "frozen", 4, 1, "creator")
    world.step(35)
    assert world.metrics()["ecology"]["food_washed"] > 10
    assert world.metrics()["food"] > 25
    by_region = {key: 0 for key in world.ecosystem.conditions}
    for _, x, y in world.render_state()["food"]:
        by_region[world.ecosystem.region_at(x, y)] += 1
    assert by_region["luminous"] > by_region["frozen"]


def test_species_track_divergence_and_retire_extinct_ids():
    tracker = SpeciesTracker()
    rng = Random(2)
    registry = InnovationRegistry(extended=True)
    founder = random_genome(rng, registry, extended=True)
    sibling = replace(founder, traits=replace(founder.traits, armor=1.12))
    diverged = replace(founder, connections=())
    first = tracker.join(founder, False, 0)
    assert tracker.join(sibling, False, 1) == first
    second = tracker.join(diverged, False, 2)
    assert first != second
    tracker.leave(first, 3)
    tracker.leave(first, 4)
    assert tracker.summary(first)["extinct"] == 4
    assert tracker.join(founder, False, 5) > second


def test_advanced_world_is_deterministic_and_neat_v2_round_trips(tmp_path):
    config = replace(EMPTY, initial_creatures=14, initial_food=25, food_per_second=4, acceleration=20)
    first = World(config, ecosystem=True, neural=True, predator_fraction=0.25)
    second = World(config, ecosystem=True, neural=True, predator_fraction=0.25)
    for world in (first, second):
        world.ecosystem.trigger("flood", "luminous", 2, 0.7, "creator")
        world.introduce_disease(4)
        world.step(150)
    assert first.snapshot() == second.snapshot()
    output = tmp_path / "v2"
    settings = TrainingSettings(population=4, generations=2, episode_ticks=8, ecosystem=True)
    train(settings, output)
    champion = load_genome(output / "champion.json")
    assert champion.version == 2 and len(champion.inputs) == 15
    creature = first.spawn_creature(60, 30, genome=champion)
    first.step()
    assert first.inspect(creature)["last_action"] is not None
