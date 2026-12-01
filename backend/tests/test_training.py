from dataclasses import replace
import json
import random

import neat
import pytest

from backend.app.evolution.brain import compile_brain
from backend.app.evolution.genome import Traits
from backend.app.simulation.world import World
from backend.app.training.checkpoints import load_genome, save_genome
from backend.app.training.evaluator import (
    HOLDOUT_SCENARIOS, TRAIN_SCENARIOS, FitnessWeights, run_episode,
)
from backend.app.training.lab_genome import LabGenome
from backend.app.training.trainer import TrainingSettings, load_config, train


def test_portable_adapter_matches_the_native_neat_network_with_a_hidden_node():
    state = random.getstate()
    try:
        config = load_config(6)
        population = neat.Population(config, seed=81)
        genome = next(iter(population.population.values()))
        genome.mutate_add_node(config.genome_config)
    finally:
        random.setstate(state)
    native = neat.nn.FeedForwardNetwork.create(genome, config)
    portable = compile_brain(genome.portable())
    assert len(genome.nodes) == 5
    for values in ([0] * 7, [1] * 7, [0.1, 0.6, 0.2, 0.8, 0.4, 1.0, 0.6]):
        assert portable.activate(values) == native.activate(values)


def test_neat_speciation_and_crossover_keep_physical_traits_heritable():
    state = random.getstate()
    try:
        config = load_config(6)
        config.species_set_config.compatibility_threshold = 0.001
        population = neat.Population(config, seed=17)
        assert len(population.species.species) > 1
        first, second, *_ = population.population.values()
        first.fitness, second.fitness = 2, 1
        first.traits = Traits(0.8, 0.8, 0.8, 0.8)
        second.traits = Traits(1.2, 1.2, 1.2, 1.2)
        child = LabGenome(200)
        child.configure_crossover(first, second, config.genome_config)
        assert set(child.portable().traits.values()) <= {0.8, 1.2}
        assert child.nodes and child.connections
    finally:
        random.setstate(state)


def test_neat_runs_reproducibly_and_saves_transferable_checkpoints(tmp_path):
    settings = TrainingSettings(seed=13, population=6, generations=3, episode_ticks=18,
                                checkpoint_every=2)
    output = tmp_path / "run"
    state = random.getstate()
    first = train(settings, output)
    second = train(settings)
    assert random.getstate() == state
    assert first["training_seconds"] > 0
    first.pop("training_seconds")
    second.pop("training_seconds")
    assert json.loads(json.dumps(first)) == json.loads(json.dumps(second))
    saved = json.loads((output / "results.json").read_text(encoding="utf-8"))
    assert saved["training"] == first["training"]
    assert len(saved["training"]) == settings.generations
    assert all(row["genomes_evaluated"] >= 4 and row["species"] >= 1 for row in saved["training"])
    assert (output / "checkpoints" / "generation-0002.json").is_file()
    original = load_genome(output / "initial-champion.json")
    champion = load_genome(output / "champion.json")
    assert champion.nodes and original.nodes
    lab_config = TRAIN_SCENARIOS[0].config
    world = World(replace(lab_config, initial_creatures=2), founder_genome=champion)
    assert all(item["genome"] is not None for item in world.snapshot()["creatures"])
    world.step(settings.episode_ticks)
    assert world.metrics()["tick"] == settings.episode_ticks
    exported = tmp_path / "living-world-creature.json"
    save_genome(exported, world.genome(1))
    scenario = HOLDOUT_SCENARIOS[0]
    assert run_episode(scenario, 18, settings.fitness, genome=load_genome(exported)) == run_episode(
        scenario, 18, settings.fitness, genome=champion,
    )


def test_held_out_runs_use_matched_seeds_across_agents_and_unfamiliar_layouts():
    train_seeds = {scenario.config.seed for scenario in TRAIN_SCENARIOS}
    heldout_seeds = [scenario.config.seed for scenario in HOLDOUT_SCENARIOS]
    assert train_seeds.isdisjoint(heldout_seeds)
    assert all(scenario.config.width != TRAIN_SCENARIOS[0].config.width
               for scenario in HOLDOUT_SCENARIOS)
    report = train(TrainingSettings(seed=6, population=4, generations=1, episode_ticks=5))
    assert {"random_action", "rule_based", "evolved"} <= report["evaluation"].keys()
    for group in report["evaluation"].values():
        assert [episode["seed"] for episode in group["episodes"]] == heldout_seeds
        assert group["evolved_wins"] + group["evolved_ties"] + group["evolved_losses"] == 12


@pytest.mark.parametrize("weights", [(0, 0, 0), (-1, 2, 0), (float("nan"), 0, 1)])
def test_fitness_weights_reject_invalid_values(weights):
    with pytest.raises(ValueError):
        FitnessWeights(*weights)
