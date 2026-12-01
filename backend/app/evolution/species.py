from collections import Counter, deque
from dataclasses import dataclass

from .genome import Genome


def genetic_distance(left: Genome, right: Genome) -> float:
    a = {gene.innovation: gene for gene in left.connections}
    b = {gene.innovation: gene for gene in right.connections}
    common = a.keys() & b.keys()
    structure = len(a.keys() ^ b.keys()) / max(len(a), len(b), 1)
    weights = sum(abs(a[key].weight - b[key].weight) for key in common) / max(1, len(common))
    traits = sum(abs(x - y) for x, y in zip(left.traits.all_values(), right.traits.all_values())) / 6
    return structure + weights * 0.4 + traits


@dataclass(slots=True)
class Species:
    id: int
    name: str
    color: str
    genome: Genome
    predator: bool
    emerged: int
    population: int = 0
    extinct: int | None = None


class SpeciesTracker:
    names = ("Aster", "Nacre", "Vesper", "Lumen", "Cinder", "Glacia", "Vitre", "Umbra")

    def __init__(self) -> None:
        self.species: dict[int, Species] = {}
        self.events: deque[dict] = deque(maxlen=24)
        self.history: deque[dict] = deque(maxlen=120)

    def join(self, genome: Genome, predator: bool, tick: int) -> int:
        # Consider extant representatives only. Once extinct, an ID stays retired.
        candidates = (
            (genetic_distance(genome, record.genome), record.id)
            for record in self.species.values()
            if record.extinct is None and record.predator == predator
        )
        distance, selected = min(candidates, default=(float("inf"), 0))
        if distance > 0.47:
            selected = len(self.species) + 1
            name = f"{self.names[(selected - 1) % len(self.names)]} {selected:02}"
            color = f"hsl({selected * 137.508 % 360:.1f} 76% 68%)"
            self.species[selected] = Species(selected, name, color, genome, predator, tick)
            self.events.append({"kind": "emergence", "species": selected, "tick": tick})
        self.species[selected].population += 1
        return selected

    def leave(self, species: int, tick: int) -> None:
        if not species:
            return
        record = self.species[species]
        record.population -= 1
        if record.population == 0:
            record.extinct = tick
            self.events.append({"kind": "extinction", "species": species, "tick": tick})

    def sample(self, tick: int, counts: Counter[int]) -> None:
        self.history.append({"tick": tick, "populations": dict(counts)})

    def summary(self, species: int) -> dict | None:
        if species not in self.species:
            return None
        record = self.species[species]
        return {
            "id": record.id, "name": record.name, "color": record.color, "predator": record.predator,
            "emerged": record.emerged, "population": record.population, "extinct": record.extinct,
        }

    def snapshot(self) -> dict:
        return {
            "active": [self.summary(id_) for id_, record in self.species.items() if record.population],
            "events": list(self.events), "history": list(self.history)[-24:],
        }
