from collections import deque
from dataclasses import asdict, dataclass, replace
from math import exp, sin, tau
from random import Random

from .creature import Creature


@dataclass(frozen=True, slots=True)
class Biome:
    id: str
    name: str
    palette: str
    bounds: tuple[float, float, float, float]
    temperature: float
    nutrients: float
    movement: float
    toxicity: float = 0


BIOMES = (
    Biome("frozen", "Frozen Abyss", "ice", (0, 0, 1 / 3, 0.5), 4, 0.44, 0.76),
    Biome("genesis", "Genesis Zone", "teal", (1 / 3, 0, 1 / 3, 0.5), 22, 1.10, 1.0),
    Biome("luminous", "Luminous Forest", "green", (2 / 3, 0, 1 / 3, 0.5), 25, 1.50, 0.93),
    Biome("toxic", "Toxic Wasteland", "violet", (0, 0.5, 0.5, 0.5), 33, 0.59, 0.91, 0.32),
    Biome("predator", "Predator Territory", "rose", (0.5, 0.5, 0.5, 0.5), 29, 0.82, 1.11),
)
BIOME_IDS = tuple(biome.id for biome in BIOMES)
EVENTS = ("drought", "flood", "toxic")


@dataclass(frozen=True, slots=True)
class Conditions:
    temperature: float
    nutrients: float
    movement: float
    toxicity: float
    washout: float = 0


@dataclass(frozen=True, slots=True)
class Hazard:
    kind: str
    region: str
    ends: int
    intensity: float


class ChemicalField:
    """Small, no-flux lattice. Signals are generic scalar simulation state."""

    cols = 24
    rows = 14

    def __init__(self, width: float, height: float) -> None:
        self.cell_width = width / self.cols
        self.cell_height = height / self.rows
        self.values = [0.0] * (self.cols * self.rows)
        self.scratch = self.values.copy()
        self.neighbors = tuple(
            tuple(
                ny * self.cols + nx
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                if 0 <= nx < self.cols and 0 <= ny < self.rows
            )
            for y in range(self.rows) for x in range(self.cols)
        )

    def index(self, x: float, y: float) -> int:
        return min(self.rows - 1, max(0, int(y / self.cell_height))) * self.cols + min(
            self.cols - 1, max(0, int(x / self.cell_width))
        )

    def sample(self, x: float, y: float) -> float:
        return self.values[self.index(x, y)]

    def emit(self, x: float, y: float, amount: float) -> None:
        index = self.index(x, y)
        self.values[index] = min(1.0, self.values[index] + amount)

    def advance(self, elapsed: float) -> None:
        rate = min(0.22, 0.55 * elapsed)
        decay = exp(-0.65 * elapsed)
        for index, adjacent in enumerate(self.neighbors):
            local = self.values[index]
            self.scratch[index] = decay * (
                local * (1 - rate * len(adjacent)) + rate * sum(self.values[i] for i in adjacent)
            )
        self.values, self.scratch = self.scratch, self.values


class Ecosystem:
    season_names = ("Spring", "Summer", "Autumn", "Winter")

    def __init__(self, width: float, height: float, hz: int, seed: int) -> None:
        self.width, self.height, self.hz = width, height, hz
        self.rng = Random(seed ^ 0xA54FF53A5F1D36F1)
        self.field = ChemicalField(width, height)
        self.stride = max(1, hz // 5)
        self.hazards: dict[tuple[str, str], Hazard] = {}
        self.overrides: dict[str, tuple[float, float]] = {}
        self.conditions: dict[str, Conditions] = {}
        self.events: deque[dict] = deque(maxlen=24)
        self.next_hazard = 38 * hz
        self.season = self.season_names[0]
        self.tick = 0
        self.single_biome: str | None = None
        self.update(0)

    def region_at(self, x: float, y: float) -> str:
        if self.single_biome:
            return self.single_biome
        if y < self.height / 2:
            return BIOME_IDS[min(2, max(0, int(3 * x / self.width)))]
        return "toxic" if x < self.width / 2 else "predator"

    def trigger(self, kind: str, region: str, seconds: float, intensity: float, source: str) -> None:
        if kind not in EVENTS or region not in BIOME_IDS or not 1 <= seconds <= 120 or not 0.1 <= intensity <= 1:
            raise ValueError("invalid environmental event or duration")
        self.hazards[kind, region] = Hazard(kind, region, self.tick + round(self.hz * seconds), intensity)
        self.events.append({"kind": kind, "region": region, "tick": self.tick, "source": source})
        self.refresh_conditions()

    def tune(self, region: str, temperature: float, nutrients: float) -> None:
        if region not in BIOME_IDS or not -16 <= temperature <= 48 or not 0 <= nutrients <= 2:
            raise ValueError("invalid biome conditions")
        self.overrides[region] = (temperature, nutrients)
        self.refresh_conditions()

    def refresh_conditions(self) -> None:
        cycle = (self.tick / (96 * self.hz)) % 1
        seasonal_heat = 7 * sin(tau * cycle)
        self.season = self.season_names[int(cycle * 4)]
        for biome in BIOMES:
            temperature, nutrients = self.overrides.get(biome.id, (biome.temperature, biome.nutrients))
            conditions = Conditions(temperature + seasonal_heat, nutrients * (1 + seasonal_heat / 40),
                                    biome.movement, biome.toxicity)
            drought = self.hazards.get(("drought", biome.id))
            flood = self.hazards.get(("flood", biome.id))
            toxic = self.hazards.get(("toxic", biome.id))
            if drought:
                conditions = replace(conditions, temperature=conditions.temperature + 8 * drought.intensity,
                                     nutrients=conditions.nutrients * (1 - 0.88 * drought.intensity))
            if flood:
                conditions = replace(conditions, movement=conditions.movement * (1 - 0.48 * flood.intensity),
                                     nutrients=conditions.nutrients * (1 - 0.55 * flood.intensity),
                                     washout=0.52 * flood.intensity)
            if toxic:
                conditions = replace(conditions, toxicity=min(1, conditions.toxicity + 0.65 * toxic.intensity),
                                     nutrients=conditions.nutrients * (1 - 0.4 * toxic.intensity))
            self.conditions[biome.id] = conditions

    def update(self, tick: int) -> None:
        self.tick = tick
        expired = False
        for key, hazard in tuple(self.hazards.items()):
            if hazard.ends <= tick:
                del self.hazards[key]
                expired = True
        if tick >= self.next_hazard:
            self.trigger(self.rng.choice(EVENTS), self.single_biome or self.rng.choice(BIOME_IDS[1:]), 14, 0.65, "seasonal")
            self.next_hazard = tick + self.rng.randint(28, 45) * self.hz
        if tick % self.stride == 0:
            self.refresh_conditions()
            if tick:
                self.field.advance(self.stride / self.hz)
        elif expired:
            self.refresh_conditions()

    def effects(self, creature: Creature) -> tuple[float, float, float]:
        env = self.conditions[creature.region]
        stress = max(0.0, abs(env.temperature - 22) - 10 * creature.body.tolerance) / 28
        mobility = env.movement / (1 + 0.50 * stress)
        metabolism = 1 + 0.55 * stress + 0.40 * env.toxicity + (0.24 if creature.infection_until else 0)
        damage = (0.020 * stress + 0.038 * env.toxicity + (0.017 if creature.infection_until else 0))
        return mobility, metabolism, damage

    def snapshot(self) -> dict:
        return {
            "season": self.season,
            "regions": [
                {
                    **asdict(biome), **asdict(self.conditions[biome.id]),
                    **({"bounds": (0, 0, 1, 1)} if self.single_biome else {}),
                    "base_temperature": self.overrides.get(biome.id, (biome.temperature, biome.nutrients))[0],
                    "base_nutrients": self.overrides.get(biome.id, (biome.temperature, biome.nutrients))[1],
                }
                for biome in BIOMES if self.single_biome in (None, biome.id)
            ],
            "hazards": [asdict(event) for event in self.hazards.values()],
            "events": list(self.events),
            "chemical": {
                "cols": self.field.cols, "rows": self.field.rows,
                "cells": [[index, round(value, 3)] for index, value in enumerate(self.field.values)
                          if value >= 0.015],
            },
        }
