"""Data-only continuation of the pinned NEAT implementation at generation boundaries."""

from itertools import count
import random

import neat
from neat.genes import DefaultConnectionGene, DefaultNodeGene
from neat.species import Species

from ..evolution.genome import Genome
from .lab_genome import LabGenome


def encode_genome(genome: LabGenome) -> dict:
    return {"key": genome.key, "fitness": genome.fitness, "genome": genome.portable().to_dict()}


def decode_genome(raw: dict) -> LabGenome:
    portable = Genome.from_dict(raw["genome"])
    genome = LabGenome(raw["key"])
    genome.version, genome.traits, genome.fitness = portable.version, portable.traits, raw["fitness"]
    for gene in portable.nodes:
        node = DefaultNodeGene(gene.key)
        node.bias, node.response, node.time_constant = gene.bias, gene.response, 1.0
        node.activation, node.aggregation = "tanh", "sum"
        genome.nodes[node.key] = node
    for gene in portable.connections:
        edge = DefaultConnectionGene((gene.source, gene.target), gene.innovation)
        edge.weight, edge.enabled = gene.weight, gene.enabled
        genome.connections[edge.key] = edge
    return genome


def counter_value(owner, name):
    counter = getattr(owner, name)
    if counter is None:
        return None
    value = next(counter)
    setattr(owner, name, count(value))
    return value


def encode(population: neat.Population) -> dict:
    reproduction = population.reproduction
    return {
        "schema": 1, "generation": population.generation, "rng": random.getstate(),
        "genomes": [encode_genome(genome) for genome in population.population.values()],
        "best": encode_genome(population.best_genome) if population.best_genome else None,
        "genome_counter": counter_value(reproduction, "genome_indexer"),
        "node_counter": counter_value(population.config.genome_config, "node_indexer"),
        "species_counter": counter_value(population.species, "indexer"),
        "innovation": reproduction.innovation_tracker.global_counter,
        "species": [{
            "id": species.key, "created": species.created, "last_improved": species.last_improved,
            "representative": species.representative.key, "members": list(species.members),
            "fitness": species.fitness, "adjusted_fitness": species.adjusted_fitness,
            "history": species.fitness_history,
        } for species in population.species.species.values()],
    }


def decode(config, raw: dict) -> neat.Population:
    if raw.get("schema") != 1:
        raise ValueError("Unsupported research checkpoint version")
    genomes = {item["key"]: decode_genome(item) for item in raw["genomes"]}
    species_set = config.species_set_type(config.species_set_config, None)
    species_set.indexer = count(raw["species_counter"])
    for item in raw["species"]:
        species = Species(item["id"], item["created"])
        species.last_improved = item["last_improved"]
        species.fitness, species.adjusted_fitness = item["fitness"], item["adjusted_fitness"]
        species.fitness_history = list(item["history"])
        species.update(genomes[item["representative"]], {key: genomes[key] for key in item["members"]})
        species_set.species[species.key] = species
        for key in species.members:
            species_set.genome_to_species[key] = species.key
    population = neat.Population(config, (genomes, species_set, raw["generation"]))
    population.best_genome = decode_genome(raw["best"]) if raw["best"] else None
    population.reproduction.genome_indexer = count(raw["genome_counter"])
    population.reproduction.innovation_tracker.global_counter = raw["innovation"]
    config.genome_config.innovation_tracker = population.reproduction.innovation_tracker
    config.genome_config.node_indexer = count(raw["node_counter"]) if raw["node_counter"] is not None else None
    rng = raw["rng"]
    random.setstate((rng[0], tuple(rng[1]), rng[2]))
    return population
