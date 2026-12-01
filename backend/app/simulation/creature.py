from dataclasses import dataclass
from typing import Protocol

from ..config import WorldConfig
from ..evolution.genome import Genome, Traits


@dataclass(frozen=True, slots=True)
class Observation:
    food_forward: float
    food_left: float
    food_right: float
    food_rear: float
    energy: float
    health: float
    hunger: float
    predator_near: float = 0.0
    prey_forward: float = 0.0
    predator_left: float = 0.0
    predator_right: float = 0.0
    temperature: float = 0.5
    chemical: float = 0.0
    chemical_left: float = 0.0
    chemical_right: float = 0.0

    def values(self, version: int = 1) -> tuple[float, ...]:
        base = (self.food_forward, self.food_left, self.food_right, self.food_rear,
                self.energy, self.health, self.hunger)
        return base if version == 1 else (*base, self.predator_near, self.prey_forward,
            self.predator_left, self.predator_right, self.temperature, self.chemical,
            self.chemical_left, self.chemical_right)


@dataclass(frozen=True, slots=True)
class Action:
    thrust: float
    turn: float
    feed: bool
    reproduce: bool = False
    attack: bool = False
    signal: float = 0.0

    def __post_init__(self) -> None:
        if not 0 <= self.thrust <= 1 or not -1 <= self.turn <= 1:
            raise ValueError("thrust must be in [0, 1] and turn must be in [-1, 1]")
        if type(self.feed) is not bool:
            raise ValueError("feed must be a boolean")
        if type(self.reproduce) is not bool:
            raise ValueError("reproduce must be a boolean")
        if type(self.attack) is not bool or not 0 <= self.signal <= 1:
            raise ValueError("attack must be a boolean and signal must be in [0, 1]")


class Policy(Protocol):
    def __call__(self, creature_id: int, observation: Observation) -> Action: ...


@dataclass(frozen=True, slots=True)
class Body:
    radius: float
    max_speed: float
    acceleration: float
    sensor_range: float
    capacity: float
    metabolism: float
    thrust_cost: float
    armor: float = 1.0
    tolerance: float = 1.0

    @classmethod
    def from_traits(cls, config: WorldConfig, traits: Traits) -> "Body":
        return cls(
            radius=config.body_radius * traits.size,
            max_speed=config.max_speed * traits.speed / (traits.size * traits.armor),
            acceleration=config.acceleration * traits.speed / (traits.size * traits.efficiency),
            sensor_range=config.sensor_range * traits.sensing,
            capacity=config.energy_capacity * traits.size**2,
            metabolism=config.metabolism * traits.size**2 * traits.sensing / traits.efficiency
                * (1 + (traits.tolerance - 1) * 0.5),
            thrust_cost=config.thrust_cost * traits.speed**2 * traits.size,
            armor=traits.armor, tolerance=traits.tolerance,
        )


@dataclass(slots=True)
class Creature:
    id: int
    x: float
    y: float
    heading: float
    energy: float
    body: Body
    genome: Genome | None = None
    health: float = 1.0
    speed: float = 0.0
    age_ticks: int = 0
    food_eaten: int = 0
    next_birth_age: int = 0
    last_observation: Observation | None = None
    last_action: Action | None = None
    predator: bool = False
    attack_ready: int = 0
    infection_until: int = 0
    infectious_at: int = 0
    immune_until: int = 0
    region: str = ""
    species: int = 0
    origin: str = "founder"
    acquired: float = 0.0
    spent: float = 0.0
    offspring: int = 0
    kills: int = 0
    attack_attempts: int = 0
    attack_hits: int = 0
    emissions: int = 0
