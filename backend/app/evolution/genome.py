from collections import deque
from dataclasses import asdict, dataclass


INPUTS = (-1, -2, -3, -4, -5, -6, -7)
OUTPUTS = (0, 1, 2, 3)
ECOSYSTEM_INPUTS = (*INPUTS, -8, -9, -10, -11, -12, -13, -14, -15)
ECOSYSTEM_OUTPUTS = (*OUTPUTS, 4, 5)
MAX_NODES = 128
MAX_CONNECTIONS = 1024


def bounded(value: float, minimum: float, maximum: float) -> float:
    return min(maximum, max(minimum, value))


def number_in_range(value: object, minimum: float, maximum: float) -> bool:
    return type(value) in (float, int) and minimum <= value <= maximum


@dataclass(frozen=True, slots=True)
class Traits:
    size: float = 1.0
    speed: float = 1.0
    sensing: float = 1.0
    efficiency: float = 1.0
    armor: float = 1.0
    tolerance: float = 1.0

    def __post_init__(self) -> None:
        if not all(number_in_range(value, 0.75, 1.25) for value in self.all_values()):
            raise ValueError("trait multipliers must be in [0.75, 1.25]")

    def values(self) -> tuple[float, float, float, float]:
        return self.size, self.speed, self.sensing, self.efficiency

    def all_values(self) -> tuple[float, ...]:
        return (*self.values(), self.armor, self.tolerance)


@dataclass(frozen=True, slots=True)
class NodeGene:
    key: int
    bias: float
    response: float = 1.0


@dataclass(frozen=True, slots=True)
class ConnectionGene:
    source: int
    target: int
    weight: float
    innovation: int
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class Genome:
    """Versioned feed-forward tanh/sum genotype with physical traits."""

    traits: Traits
    nodes: tuple[NodeGene, ...]
    connections: tuple[ConnectionGene, ...]
    version: int = 1

    @property
    def inputs(self) -> tuple[int, ...]:
        return INPUTS if self.version == 1 else ECOSYSTEM_INPUTS

    @property
    def outputs(self) -> tuple[int, ...]:
        return OUTPUTS if self.version == 1 else ECOSYSTEM_OUTPUTS

    def __post_init__(self) -> None:
        if type(self.version) is not int or self.version not in (1, 2):
            raise ValueError("unsupported genome format")
        if self.version == 1 and (self.traits.armor != 1 or self.traits.tolerance != 1):
            raise ValueError("armor and tolerance require an ecosystem genome")
        if not (len(self.outputs) <= len(self.nodes) <= MAX_NODES + 2 * (self.version == 2) and
                len(self.connections) <= MAX_CONNECTIONS):
            raise ValueError("genome graph exceeds supported size or is missing outputs")
        node_keys = {node.key for node in self.nodes}
        if len(node_keys) != len(self.nodes) or not node_keys.issuperset(self.outputs):
            raise ValueError("node keys must be unique and include all outputs")
        if not all(
            type(node.key) is int and 0 <= node.key < 2**53
            and number_in_range(node.bias, -8, 8)
            and number_in_range(node.response, 0.25, 2.0)
            for node in self.nodes
        ):
            raise ValueError("invalid node key, bias, or response")
        pairs: set[tuple[int, int]] = set()
        innovations: set[int] = set()
        outgoing: dict[int, list[int]] = {key: [] for key in (*self.inputs, *node_keys)}
        incoming = dict.fromkeys(outgoing, 0)
        for gene in self.connections:
            pair = (gene.source, gene.target)
            if (
                type(gene.source) is not int or gene.source not in outgoing
                or type(gene.target) is not int or gene.target not in node_keys
                or type(gene.innovation) is not int or not 0 < gene.innovation < 2**53
                or not number_in_range(gene.weight, -8, 8) or type(gene.enabled) is not bool
                or pair in pairs or gene.innovation in innovations
            ):
                raise ValueError("invalid or duplicate connection gene")
            pairs.add(pair)
            innovations.add(gene.innovation)
            outgoing[gene.source].append(gene.target)
            incoming[gene.target] += 1
        ready = deque(key for key, count in incoming.items() if count == 0)
        visited = 0
        while ready:
            visited += 1
            for target in outgoing[ready.popleft()]:
                incoming[target] -= 1
                if incoming[target] == 0:
                    ready.append(target)
        if visited != len(incoming):
            raise ValueError("genome connections must form an acyclic graph")

    def to_dict(self) -> dict:
        traits = asdict(self.traits)
        if self.version == 1:
            del traits["armor"], traits["tolerance"]
        return {
            "version": self.version,
            "traits": traits,
            "nodes": [asdict(node) for node in self.nodes],
            "connections": [asdict(gene) for gene in self.connections],
        }

    @classmethod
    def from_dict(cls, document: object) -> "Genome":
        if (not isinstance(document, dict) or set(document) != {
            "version", "traits", "nodes", "connections"
        } or type(document["version"]) is not int or document["version"] not in (1, 2)):
            raise ValueError("unsupported genome format")
        try:
            if not isinstance(document["nodes"], list) or not isinstance(document["connections"], list):
                raise ValueError("nodes and connections must be JSON arrays")
            if (len(document["nodes"]) > MAX_NODES + 2 * (document["version"] == 2)
                    or len(document["connections"]) > MAX_CONNECTIONS):
                raise ValueError("genome graph exceeds supported size")
            return cls(
                Traits(**document["traits"]),
                tuple(NodeGene(**node) for node in document["nodes"]),
                tuple(ConnectionGene(**connection) for connection in document["connections"]),
                document["version"],
            )
        except TypeError as error:
            raise ValueError("invalid genome structure") from error
