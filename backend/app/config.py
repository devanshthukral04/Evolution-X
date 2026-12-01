from dataclasses import dataclass
from math import pi


@dataclass(frozen=True, slots=True)
class WorldConfig:
    seed: int = 42
    width: float = 480.0
    height: float = 300.0
    tick_hz: int = 30
    initial_creatures: int = 48
    initial_food: int = 200
    population_limit: int = 300
    food_limit: int = 600
    food_per_second: int = 10
    food_energy: float = 9.0
    body_radius: float = 2.0
    food_radius: float = 1.0
    sensor_range: float = 36.0
    acceleration: float = 36.0
    max_speed: float = 24.0
    drag: float = 1.25
    turn_speed: float = pi
    energy_capacity: float = 45.0
    start_energy: float = 18.0
    metabolism: float = 1.0
    thrust_cost: float = 0.9
    starvation_damage: float = 0.5
    max_age_ticks: int = 3600
    reproduction: bool = True

    def __post_init__(self) -> None:
        if type(self.reproduction) is not bool:
            raise ValueError("reproduction must be a boolean")
        integer_bounds = {
            "seed": (-(2**63), 2**63 - 1),
            "tick_hz": (1, 240),
            "population_limit": (1, 300),
            "initial_creatures": (0, self.population_limit),
            "food_limit": (0, 5000),
            "initial_food": (0, self.food_limit),
            "food_per_second": (0, 1000),
            "max_age_ticks": (1, 10_000_000),
        }
        for name, (minimum, maximum) in integer_bounds.items():
            value = getattr(self, name)
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}]")

        real_bounds = {
            "width": (1, 10_000),
            "height": (1, 10_000),
            "body_radius": (0.001, 100),
            "food_radius": (0.001, 100),
            "sensor_range": (0.001, 10_000),
            "acceleration": (0, 1000),
            "max_speed": (0, 1000),
            "drag": (0, 100),
            "turn_speed": (0, 100),
            "energy_capacity": (0.001, 100_000),
            "food_energy": (0.001, 100_000),
            "metabolism": (0, 1000),
            "thrust_cost": (0, 1000),
            "starvation_damage": (0, 1),
            "start_energy": (0, self.energy_capacity),
        }
        for name, (minimum, maximum) in real_bounds.items():
            value = getattr(self, name)
            if type(value) not in (int, float) or not minimum <= value <= maximum:
                raise ValueError(f"{name} must be a finite number in [{minimum}, {maximum}]")
        if min(self.width, self.height) < 2 * max(self.body_radius, self.food_radius):
            raise ValueError("world dimensions must fit the creature and food radii")

    @property
    def dt(self) -> float:
        return 1 / self.tick_hz
