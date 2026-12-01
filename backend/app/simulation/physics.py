from dataclasses import dataclass
from math import cos, floor, hypot, sin, sqrt, tau
from typing import Iterable, Iterator

from ..config import WorldConfig
from .creature import Action, Creature


@dataclass(frozen=True, slots=True)
class Circle:
    x: float
    y: float
    radius: float


class SpatialHash:
    """Index entity centers for exact-radius queries."""

    def __init__(self, cell_size: float) -> None:
        self.cell_size = cell_size
        self._cells: dict[tuple[int, int], dict[int, tuple[float, float]]] = {}

    def _cell(self, x: float, y: float) -> tuple[int, int]:
        return floor(x / self.cell_size), floor(y / self.cell_size)

    def add(self, entity_id: int, x: float, y: float) -> None:
        self._cells.setdefault(self._cell(x, y), {})[entity_id] = (x, y)

    def remove(self, entity_id: int, x: float, y: float) -> None:
        cell = self._cell(x, y)
        bucket = self._cells[cell]
        del bucket[entity_id]
        if not bucket:
            del self._cells[cell]

    def nearby(self, x: float, y: float, radius: float) -> Iterator[int]:
        min_col, min_row = self._cell(x - radius, y - radius)
        max_col, max_row = self._cell(x + radius, y + radius)
        radius_squared = radius * radius
        for col in range(min_col, max_col + 1):
            for row in range(min_row, max_row + 1):
                bucket = self._cells.get((col, row))
                if bucket is not None:
                    for entity_id, (entity_x, entity_y) in bucket.items():
                        if (entity_x - x) ** 2 + (entity_y - y) ** 2 <= radius_squared:
                            yield entity_id


def propose_motion(
    creature: Creature, action: Action, config: WorldConfig, mobility: float = 1
) -> tuple[float, float, float, float]:
    dt = config.dt
    heading = (creature.heading + action.turn * config.turn_speed * dt) % tau
    speed = min(
        creature.body.max_speed * mobility,
        (creature.speed + action.thrust * creature.body.acceleration * dt * mobility) / (1 + config.drag * dt),
    )
    return creature.x + cos(heading) * speed * dt, creature.y + sin(heading) * speed * dt, heading, speed


def travel_fraction(
    x: float,
    y: float,
    dx: float,
    dy: float,
    radius: float,
    config: WorldConfig,
    colliders: Iterable[Circle],
) -> float:
    """Find the first intersection along a motion segment, including the arena walls."""
    length = hypot(dx, dy)
    if length == 0:
        return 1.0

    fraction = 1.0
    if dx > 0:
        fraction = min(fraction, (config.width - radius - x) / dx)
    elif dx < 0:
        fraction = min(fraction, (radius - x) / dx)
    if dy > 0:
        fraction = min(fraction, (config.height - radius - y) / dy)
    elif dy < 0:
        fraction = min(fraction, (radius - y) / dy)

    # Solve the distance-to-center quadratic using the expanded collider radius.
    motion_squared = length * length
    for collider in colliders:
        offset_x, offset_y = x - collider.x, y - collider.y
        projection = offset_x * dx + offset_y * dy
        if projection >= 0:
            continue
        separation = offset_x**2 + offset_y**2 - (radius + collider.radius) ** 2
        discriminant = projection**2 - motion_squared * separation
        if discriminant > 0:
            contact = separation / (-projection + sqrt(discriminant))
            fraction = min(fraction, contact)

    # Leave a tiny gap to prevent floating point overlap on the next tick.
    return max(0.0, fraction - 1e-9 / length) if fraction < 1 else 1.0
