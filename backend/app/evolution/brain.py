from neat.activations import tanh_activation
from neat.graphs import feed_forward_layers
from neat.nn import FeedForwardNetwork

from ..simulation.creature import Action, Observation
from .genome import Genome


def compile_brain(genome: Genome) -> FeedForwardNetwork:
    nodes = {node.key: node for node in genome.nodes}
    connections = [gene for gene in genome.connections if gene.enabled]
    layers, required = feed_forward_layers(
        genome.inputs, genome.outputs, [(gene.source, gene.target) for gene in connections]
    )
    used_sources = required.union(genome.inputs)
    links = {key: [] for key in required}
    for gene in connections:
        if gene.target in links and gene.source in used_sources:
            links[gene.target].append((gene.source, gene.weight))
    return FeedForwardNetwork(
        list(genome.inputs), list(genome.outputs),
        [
            (key, tanh_activation, sum, nodes[key].bias, nodes[key].response, links[key])
            for layer in layers for key in sorted(layer)
        ],
    )


class NeuralPolicy:
    def __init__(self, genome: Genome) -> None:
        self.network = compile_brain(genome)
        self.version = genome.version

    def __call__(self, creature_id: int, observation: Observation) -> Action:
        thrust, turn, feed, reproduce, *extras = self.network.activate(observation.values(self.version))
        attack, signal = extras if extras else (0.0, 0.0)
        return Action((thrust + 1) / 2, turn, feed > 0, reproduce > 0, attack > 0, max(0.0, signal))
