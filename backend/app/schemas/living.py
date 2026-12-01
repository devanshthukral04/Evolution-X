from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Region = Literal["genesis", "frozen", "luminous", "toxic", "predator"]
WorldName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class WorldRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preset: Literal["genesis", "survival", "predator", "social", "extreme", "custom"] = "genesis"
    seed: int = Field(default=42, strict=True, ge=-2147483648, le=2147483647)
    population: int | None = Field(default=None, strict=True, ge=1, le=300)
    food: int | None = Field(default=None, strict=True, ge=0, le=450)
    regeneration: int | None = Field(default=None, strict=True, ge=0, le=50)
    metabolism: float | None = Field(default=None, strict=True, ge=0.1, le=3)
    predators: float | None = Field(default=None, strict=True, ge=0, le=0.5)
    stock: Literal["random", "champion"] = "random"
    playing: bool = Field(default=True, strict=True)
    name: WorldName | None = None
    extinction: Literal["natural", "resilience", "recovery", "experiment"] = "natural"
    drag: float = Field(default=1.25, strict=True, ge=0.2, le=5)
    reproduction: bool = Field(default=True, strict=True)
    communication: bool = Field(default=True, strict=True)
    biome: Region | None = None

class SaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    epoch: int = Field(strict=True, ge=1)
    name: WorldName | None = None


class RenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: WorldName


class LibrarySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    autosave: Literal[0, 15, 30, 60, 120, 300]


class BranchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    world_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    ticks: int = Field(default=90, ge=10, le=120)
    region: Region = "genesis"
    temperature: float | None = Field(default=None, ge=-16, le=48)
    nutrients: float | None = Field(default=None, ge=0, le=2)
    mutation: float | None = Field(default=None, ge=0, le=1)
    predator_fraction: float | None = Field(default=None, ge=0, le=0.5)


class CommandBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    epoch: int = Field(strict=True, ge=1)


class Playback(CommandBase):
    type: Literal["play", "pause", "reset"]


class Speed(CommandBase):
    type: Literal["speed"]
    value: Literal[0.25, 0.5, 1, 2, 4]

    @field_validator("value", mode="before")
    @classmethod
    def numeric_speed(cls, value):
        if type(value) not in (int, float):
            raise ValueError("speed must be numeric")
        return value


class Placement(CommandBase):
    type: Literal["spawn", "spawn_predator", "food", "obstacle", "remove_obstacle"]
    x: float = Field(strict=True, ge=0, le=384)
    y: float = Field(strict=True, ge=0, le=225)
    radius: float = Field(default=7, strict=True, ge=2, le=24)


class Event(CommandBase):
    type: Literal["event"]
    kind: Literal["drought", "flood", "toxic"]
    region: Region
    seconds: float = Field(default=15, strict=True, ge=1, le=120)
    intensity: float = Field(default=0.7, strict=True, ge=0.1, le=1)


class Tune(CommandBase):
    type: Literal["tune"]
    region: Region
    temperature: float = Field(strict=True, ge=-16, le=48)
    nutrients: float = Field(strict=True, ge=0, le=2)


class SpecimenCommand(CommandBase):
    type: Literal["infect", "clone"]
    creature_id: int = Field(strict=True, ge=1)


class EditTraits(CommandBase):
    type: Literal["edit_traits"]
    creature_id: int = Field(strict=True, ge=1)
    armor: float = Field(strict=True, ge=0.75, le=1.25)
    tolerance: float = Field(strict=True, ge=0.75, le=1.25)


class Mutation(CommandBase):
    type: Literal["mutation"]
    value: float = Field(strict=True, ge=0, le=1)


WorldCommand = Annotated[
    Playback | Speed | Placement | Event | Tune | SpecimenCommand | EditTraits | Mutation,
    Field(discriminator="type"),
]
