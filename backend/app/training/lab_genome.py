import random

import neat

from ..evolution.genome import MAX_CONNECTIONS, MAX_NODES, ConnectionGene, Genome, NodeGene, Traits
from ..evolution.mutation import mutate_traits


class LabGenome(neat.DefaultGenome):
    """Extend NEAT-Python's genotype with physical traits and a portable adapter."""

    def configure_new(self, config) -> None:
        super().configure_new(config)
        self.version = 2 if len(config.output_keys) == 6 else 1
        self.traits = mutate_traits(Traits(), random, 1.0, self.version == 2)

    def configure_crossover(self, genome1, genome2, config) -> None:
        rate = getattr(config, "crossover_rate", 1.0)
        if rate < 1 and random.random() >= rate:
            parent = genome1 if genome1.fitness > genome2.fitness else genome2
            self.version, self.traits = parent.version, parent.traits
            self.nodes = {key: gene.copy() for key, gene in parent.nodes.items()}
            self.connections = {key: gene.copy() for key, gene in parent.connections.items()}
            return
        super().configure_crossover(genome1, genome2, config)
        self.version = genome1.version
        first = genome1.traits.all_values() if self.version == 2 else genome1.traits.values()
        second = genome2.traits.all_values() if self.version == 2 else genome2.traits.values()
        self.traits = Traits(*(
            random.choice(pair) for pair in zip(first, second)
        ))

    def mutate(self, config) -> None:
        super().mutate(config)
        self.traits = mutate_traits(self.traits, random, getattr(config, "trait_mutation_rate", 0.35),
                                    self.version == 2)

    def mutate_add_node(self, config) -> None:
        if len(self.nodes) < MAX_NODES + 2 * (len(config.output_keys) == 6) and len(self.connections) + 2 <= MAX_CONNECTIONS:
            super().mutate_add_node(config)

    def mutate_add_connection(self, config) -> None:
        if len(self.connections) < MAX_CONNECTIONS:
            super().mutate_add_connection(config)

    def distance(self, other, config) -> float:
        trait_distance = sum(abs(a - b) for a, b in zip(self.traits.all_values(), other.traits.all_values()))
        return super().distance(other, config) + 0.25 * trait_distance

    def portable(self) -> Genome:
        return Genome(
            self.traits,
            tuple(NodeGene(node.key, node.bias, node.response) for node in self.nodes.values()),
            tuple(
                ConnectionGene(*gene.key, gene.weight, gene.innovation, gene.enabled)
                for gene in self.connections.values()
            ),
            self.version,
        )
