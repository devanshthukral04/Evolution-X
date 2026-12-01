from dataclasses import dataclass
from typing import Iterator

from .physics import SpatialHash


@dataclass(frozen=True, slots=True)
class Food:
    id: int
    x: float
    y: float
    energy: float


class FoodField:
    def __init__(self, cell_size: float) -> None:
        self._items: dict[int, Food] = {}
        self._index = SpatialHash(cell_size)
        self._next_id = 1

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[Food]:
        return iter(self._items.values())

    def add(self, x: float, y: float, energy: float) -> Food:
        item = Food(self._next_id, x, y, energy)
        self._next_id += 1
        self._items[item.id] = item
        self._index.add(item.id, x, y)
        return item

    def remove(self, item: Food) -> None:
        del self._items[item.id]
        self._index.remove(item.id, item.x, item.y)

    def nearby(self, x: float, y: float, radius: float) -> Iterator[Food]:
        for item_id in self._index.nearby(x, y, radius):
            yield self._items[item_id]

    def closest_touching(self, x: float, y: float, radius: float) -> Food | None:
        return min(
            self.nearby(x, y, radius),
            key=lambda item: ((item.x - x) ** 2 + (item.y - y) ** 2, item.id),
            default=None,
        )
