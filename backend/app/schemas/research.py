from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ResearchModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Arena(ResearchModel):
    layout: Literal["multi", "genesis", "frozen", "toxic", "predator", "luminous", "legacy"] = "multi"
    population: int = Field(8, ge=1, le=60)
    predators: float = Field(0.2, ge=0, le=0.5)
    resources: float = Field(1.0, ge=0.2, le=2.0)
    stress: float = Field(0.0, ge=0, le=1)
    communication: bool = True
    mutation: float = Field(0.25, ge=0, le=1)
    focal: Literal["prey", "predator"] = "prey"
    protocol: Literal["legacy_colony", "matched_focal"] = "legacy_colony"

    @model_validator(mode="after")
    def compatible(self):
        if self.layout == "legacy" and (self.predators or self.stress or self.focal == "predator"):
            raise ValueError("Legacy arenas require zero predators and stress, with a prey focal organism")
        return self


class Weights(ResearchModel):
    survival: float = Field(8, ge=0, le=100)
    food: float = Field(6, ge=0, le=100)
    efficiency: float = Field(3, ge=0, le=100)
    reproduction: float = Field(2, ge=0, le=100)
    adaptation: float = Field(2, ge=0, le=100)
    exploration: float = Field(1, ge=0, le=100)
    predation: float = Field(5, ge=0, le=100)

    @model_validator(mode="after")
    def nonzero(self):
        if not any(self.model_dump().values()):
            raise ValueError("At least one fitness weight must be positive")
        return self


class LabSettings(ResearchModel):
    name: str = Field("Neural adaptation", min_length=1, max_length=80)
    genome_version: Literal[1, 2] = 2
    seed: int = Field(42, ge=0, le=2_147_483_647)
    population: int = Field(18, ge=4, le=96)
    generations: int = Field(12, ge=1, le=100)
    ticks: int = Field(240, ge=10, le=2400)
    training_seeds: int = Field(2, ge=1, le=4)
    workers: int = Field(2, ge=1, le=6)
    weight_mutation: float = Field(0.7, ge=0, le=1)
    node_mutation: float = Field(0.13, ge=0, le=1)
    connection_mutation: float = Field(0.18, ge=0, le=1)
    trait_mutation: float = Field(0.35, ge=0, le=1)
    crossover: float = Field(0.8, ge=0, le=1)
    compatibility: float = Field(2.2, ge=0.3, le=10)
    elite: int = Field(1, ge=0, le=4)
    patience: int = Field(0, ge=0, le=100)
    target: float | None = Field(None, ge=0, le=700)
    checkpoint_interval: int = Field(5, ge=1, le=100)
    arena: Arena = Field(default_factory=Arena)
    fitness: Weights = Field(default_factory=Weights)

    @model_validator(mode="after")
    def budget(self):
        if (self.genome_version == 1) != (self.arena.layout == "legacy"):
            raise ValueError("Version 1 uses the legacy arena and version 2 requires a biome arena")
        if self.elite >= self.population:
            raise ValueError("Elitism must leave room for offspring")
        if self.population * self.generations * self.ticks * self.training_seeds * self.arena.population > 160_000_000:
            raise ValueError("Combined training workload exceeds the local run budget")
        return self


class Arm(ResearchModel):
    label: str = Field(min_length=1, max_length=60)
    policy: Literal["random", "rule", "evolved"]
    champion: str | None = Field(None, pattern=r"^[a-f0-9]{12}$|^milestone-2$")
    arena: Arena = Field(default_factory=Arena)

    @model_validator(mode="after")
    def model_required(self):
        if (self.policy == "evolved") != bool(self.champion):
            raise ValueError("Specify a champion only for the evolved policy")
        return self


class ExperimentSettings(ResearchModel):
    name: str = Field("Matched ecosystem comparison", min_length=1, max_length=80)
    seeds: list[int] = Field(min_length=2, max_length=24)
    ticks: int = Field(360, ge=10, le=2400)
    workers: int = Field(2, ge=1, le=6)
    fitness: Weights = Field(default_factory=Weights)
    arms: list[Arm] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def unique_values(self):
        if len(set(self.seeds)) != len(self.seeds) or any(not 0 <= seed <= 2_147_483_647 for seed in self.seeds):
            raise ValueError("Use distinct seeds in the range 0–2147483647")
        if len({arm.label for arm in self.arms}) != len(self.arms):
            raise ValueError("Each experiment arm needs a unique label")
        return self


class ChampionImport(ResearchModel):
    name: str = Field(min_length=1, max_length=80)
    genome: dict
