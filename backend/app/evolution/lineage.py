from dataclasses import dataclass


@dataclass(slots=True)
class LineageRecord:
    creature_id: int
    parent_id: int | None
    depth: int
    born_tick: int
    died_tick: int | None = None
    cause: str | None = None
