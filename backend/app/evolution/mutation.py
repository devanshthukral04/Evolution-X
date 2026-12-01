from dataclasses import dataclass, replace
from random import Random
from typing import Protocol

from neat.graphs import creates_cycle

from .genome import (
    ECOSYSTEM_INPUTS, ECOSYSTEM_OUTPUTS, INPUTS, MAX_CONNECTIONS, MAX_NODES, OUTPUTS,
    ConnectionGene, Genome, NodeGene, Traits,
    bounded, number_in_range,
)


@dataclass(frozen=True, slots=True)
class MutationRates:
    weight: float = 0.25
    trait: float = 0.3
    split: float = 0.05
    connect: float = 0.08

    def __post_init__(self) -> None:
        if not all(number_in_range(rate, 0, 1)
                   for rate in (self.weight, self.trait, self.split, self.connect)):
            raise ValueError("mutation probabilities must be in [0, 1]")


class TraitRandom(Protocol):
    def random(self) -> float: ...
    def gauss(self, mu: float, sigma: float) -> float: ...


def mutate_traits(traits: Traits, rng: TraitRandom, rate: float, extended: bool = False) -> Traits:
    return Traits(*(
        bounded(value + rng.gauss(0, 0.075), 0.75, 1.25) if rng.random() < rate else value
        for value in (traits.all_values() if extended else traits.values())
    ))


class InnovationRegistry:
    """Keep connection and split identities stable across overlapping births."""

    def __init__(self, extended: bool = False) -> None:
        self._edges: dict[tuple[int, int], int] = {}
        self._splits: dict[int, int] = {}
        self._imports: dict[Genome, Genome] = {}
        self._next_node = len(ECOSYSTEM_OUTPUTS if extended else OUTPUTS)

    def connection(self, source: int, target: int, weight: float) -> ConnectionGene:
        innovation = self._edges.setdefault((source, target), len(self._edges) + 1)
        return ConnectionGene(source, target, weight, innovation)

    def _hidden_node(self) -> int:
        key = self._next_node
        self._next_node += 1
        return key

    def split_node(self, innovation: int) -> int:
        if innovation not in self._splits:
            self._splits[innovation] = self._hidden_node()
        return self._splits[innovation]

    def adopt(self, genome: Genome) -> Genome:
        if genome not in self._imports:
            # Another world or training run owns its numbering. Give imported
            # hidden nodes fresh local IDs and preserve the expressed phenotype.
            self._next_node = max(self._next_node, len(genome.outputs))
            keys = {node.key: self._hidden_node() for node in genome.nodes if node.key not in genome.outputs}
            nodes = tuple(replace(node, key=keys.get(node.key, node.key)) for node in genome.nodes)
            connections = tuple(
                replace(
                    self.connection(keys.get(gene.source, gene.source),
                                    keys.get(gene.target, gene.target), gene.weight),
                    enabled=gene.enabled,
                )
                for gene in genome.connections
            )
            self._imports[genome] = Genome(genome.traits, nodes, connections, genome.version)
        return self._imports[genome]


def upgrade_genome(genome: Genome) -> Genome:
    """Append inert outputs and remap old hidden IDs that occupy the new output space."""
    if genome.version == 2:
        return genome
    keys = {node.key for node in genome.nodes}
    vacant = (key for key in range(6, MAX_NODES + 8) if key not in keys)
    remap = {key: next(vacant) for key in (4, 5) if key in keys}
    return Genome(
        genome.traits,
        tuple(replace(node, key=remap.get(node.key, node.key)) for node in genome.nodes)
        + (NodeGene(4, 0), NodeGene(5, 0)),
        tuple(replace(gene, source=remap.get(gene.source, gene.source),
                      target=remap.get(gene.target, gene.target)) for gene in genome.connections),
        2,
    )


def random_genome(rng: Random, registry: InnovationRegistry, extended: bool = False) -> Genome:
    inputs, outputs = (ECOSYSTEM_INPUTS, ECOSYSTEM_OUTPUTS) if extended else (INPUTS, OUTPUTS)
    return Genome(
        mutate_traits(Traits(), rng, 1.0, extended),
        tuple(NodeGene(key, bounded(rng.gauss(0, 0.5), -8, 8)) for key in outputs),
        tuple(
            registry.connection(source, target, bounded(rng.gauss(0, 0.7), -8, 8))
            for target in outputs for source in inputs
        ),
        2 if extended else 1,
    )


def mutate_genome(
    parent: Genome, rng: Random, registry: InnovationRegistry, rates: MutationRates
) -> Genome:
    def perturb(value: float) -> float:
        if rng.random() < rates.weight:
            return bounded(value + rng.gauss(0, 0.25), -8, 8)
        return value

    nodes = {node.key: replace(node, bias=perturb(node.bias)) for node in parent.nodes}
    connections = {
        (gene.source, gene.target): replace(gene, weight=perturb(gene.weight))
        for gene in parent.connections
    }
    if (rng.random() < rates.split and len(nodes) < MAX_NODES + 2 * (parent.version == 2)
            and len(connections) + 2 <= MAX_CONNECTIONS):
        enabled = [gene for gene in connections.values() if gene.enabled]
        if enabled:
            gene = rng.choice(enabled)
            key = registry.split_node(gene.innovation)
            if key not in nodes:
                nodes[key] = NodeGene(key, 0.0)
                connections[gene.source, gene.target] = replace(gene, enabled=False)
                connections[gene.source, key] = registry.connection(gene.source, key, 1.0)
                connections[key, gene.target] = registry.connection(key, gene.target, gene.weight)
    if rng.random() < rates.connect and len(connections) < MAX_CONNECTIONS:
        for _ in range(24):
            source = rng.choice((*parent.inputs, *nodes))
            target = rng.choice(tuple(nodes))
            pair = (source, target)
            if pair not in connections and not creates_cycle(connections, pair):
                connections[pair] = registry.connection(source, target, rng.uniform(-1, 1))
                break
    return Genome(
        mutate_traits(parent.traits, rng, rates.trait, parent.version == 2),
        tuple(nodes.values()), tuple(connections.values()),
        parent.version,
    )
