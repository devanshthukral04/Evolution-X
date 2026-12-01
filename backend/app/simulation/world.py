from collections import Counter, deque
from dataclasses import asdict, replace
from math import cos, exp, fsum, hypot, isfinite, sin, tau
from random import Random
from typing import Iterator

from ..config import WorldConfig
from ..evolution.brain import NeuralPolicy
from ..evolution.genome import Genome, Traits
from ..evolution.lineage import LineageRecord
from ..evolution.mutation import InnovationRegistry, MutationRates, mutate_genome, random_genome, upgrade_genome
from ..evolution.species import SpeciesTracker, genetic_distance
from ..training.baselines import RandomActionBaseline
from .creature import Action, Body, Creature, Observation, Policy
from .ecosystem import Ecosystem
from .physics import Circle, SpatialHash, propose_motion, travel_fraction
from .resources import FoodField
from .sensors import observe


class World:
    """Own the simulation state and advance it by whole, fixed-duration ticks."""

    def __init__(
        self,
        config: WorldConfig,
        *,
        policy: Policy | None = None,
        obstacles: tuple[Circle, ...] = (),
        neural: bool = False,
        founder_genome: Genome | None = None,
        mutation_rates: MutationRates = MutationRates(),
        ecosystem: bool = False,
        predator_fraction: float = 0.0,
        biome: str | None = None,
        communication: bool = True,
    ) -> None:
        self.config = config
        self.tick = 0
        self._rng = Random(config.seed)
        self._priority_rng = Random(config.seed ^ 0xBB67AE8584CAA73B)
        self._genetic_rng = Random(config.seed ^ 0x3C6EF372FE94F82B)
        if not 0 <= predator_fraction <= 0.5 or (predator_fraction and not ecosystem):
            raise ValueError("predator fraction must be in [0, 0.5] and requires an ecosystem")
        self.ecosystem = Ecosystem(config.width, config.height, config.tick_hz, config.seed) if ecosystem else None
        if self.ecosystem:
            self.ecosystem.single_biome = biome
        self.communication = communication
        self.species = SpeciesTracker() if ecosystem else None
        self._ecology_counts = dict.fromkeys(
            ("attacks", "predations", "infections", "recoveries", "signals", "migrations", "food_washed"), 0
        )
        self._ecological_food_credit = 0.0
        self._innovations = InnovationRegistry(extended=ecosystem or (founder_genome is not None and founder_genome.version == 2))
        self._neural_founders = neural
        self._mutation_rates = mutation_rates
        self._policy = policy if policy is not None else RandomActionBaseline(
            config.seed ^ 0x6A09E667F3BCC909
        )
        self._creatures: dict[int, Creature] = {}
        self._brains: dict[int, NeuralPolicy] = {}
        self._lineage: dict[int, LineageRecord] = {}
        self._births = 0
        self.population_history: deque[dict] = deque(maxlen=120)
        self.mutation_history: deque[dict] = deque(maxlen=120)
        self._deepest_ancestry = 0
        self._baseline_body = Body.from_traits(config, Traits())
        self._max_creature_radius = config.body_radius
        self._next_id = 1
        self._food_credit = 0
        self._food_consumed = 0
        self._deaths = {"starvation": 0, "old_age": 0}
        if ecosystem:
            self._deaths.update(predation=0, environment=0, disease=0)
        self._energy_introduced = 0.0
        self._energy_gained = 0.0
        self._energy_spent = 0.0
        self._energy_discarded = 0.0
        self._energy_at_death = 0.0

        if len(obstacles) > 128:
            raise ValueError("a world supports at most 128 obstacles")
        self._obstacles = tuple(obstacles)
        cell_size = max(8.0, config.sensor_range / 2)
        self._creature_index = SpatialHash(cell_size)
        self._obstacle_index = SpatialHash(cell_size)
        self._foods = FoodField(cell_size)
        for index, obstacle in enumerate(self._obstacles):
            if not 0 < obstacle.radius <= 100:
                raise ValueError("obstacle radius must be in (0, 100]")
            self._validate_position(obstacle.x, obstacle.y, obstacle.radius)
            self._obstacle_index.add(index, obstacle.x, obstacle.y)
        self._max_obstacle_radius = max((item.radius for item in self._obstacles), default=0.0)

        for index in range(config.initial_creatures):
            genome = self._founder(founder_genome)
            body = self._body(genome)
            predator = index < round(config.initial_creatures * predator_fraction)
            position = self._sample_position(body.radius, avoid_creatures=True, territory=predator)
            if position is None:
                raise ValueError("could not place the initial population with the given geometry")
            self._spawn_founder(*position, self._rng.random() * tau, body, genome, predator)
        for _ in range(config.initial_food):
            if not self._spawn_random_food():
                raise ValueError("could not place initial food with the given geometry")

    def _validate_position(self, x: float, y: float, radius: float) -> None:
        if not (radius <= x <= self.config.width - radius and
                radius <= y <= self.config.height - radius):
            raise ValueError("the entity must fit within the world boundary")

    def _nearby_obstacles(self, x: float, y: float, reach: float) -> Iterator[Circle]:
        if self._obstacles:
            for index in self._obstacle_index.nearby(x, y, reach + self._max_obstacle_radius):
                yield self._obstacles[index]

    def _intersects_obstacle(self, x: float, y: float, radius: float) -> bool:
        return any(
            (item.x - x) ** 2 + (item.y - y) ** 2 < (radius + item.radius) ** 2
            for item in self._nearby_obstacles(x, y, radius)
        )

    def _intersects_creature(self, x: float, y: float, radius: float) -> bool:
        reach = radius + self._max_creature_radius
        return any(
            (item.x - x) ** 2 + (item.y - y) ** 2 < (radius + item.body.radius) ** 2
            for item in (
                self._creatures[entity_id]
                for entity_id in self._creature_index.nearby(x, y, reach)
            )
        )

    def _sample_position(self, radius: float, *, avoid_creatures: bool,
                         territory: bool = False) -> tuple[float, float] | None:
        for _ in range(64):
            x = self._rng.uniform(self.config.width / 2 if territory else radius, self.config.width - radius)
            y = self._rng.uniform(self.config.height / 2 if territory else radius, self.config.height - radius)
            if self._intersects_obstacle(x, y, radius):
                continue
            if avoid_creatures and self._intersects_creature(x, y, radius):
                continue
            return x, y
        return None

    def _body(self, genome: Genome | None) -> Body:
        return self._baseline_body if genome is None else Body.from_traits(self.config, genome.traits)

    def _founder(self, genome: Genome | None) -> Genome | None:
        if genome is not None:
            return self._innovations.adopt(upgrade_genome(genome) if self.ecosystem else genome)
        if self._neural_founders:
            return random_genome(self._genetic_rng, self._innovations, self.ecosystem is not None)
        return None

    def spawn_creature(
        self, x: float, y: float, *, heading: float = 0.0, genome: Genome | None = None,
        predator: bool = False, origin: str = "founder",
    ) -> int:
        """Place a founder, optionally transferring a portable genome into the world."""
        if predator and not self.ecosystem:
            raise ValueError("predators require an ecosystem")
        if len(self._creatures) >= self.config.population_limit:
            raise ValueError("population limit reached")
        if not isfinite(heading):
            raise ValueError("heading must be finite")
        genome = self._founder(genome)
        body = self._body(genome)
        self._validate_position(x, y, body.radius)
        if self._intersects_obstacle(x, y, body.radius) or self._intersects_creature(x, y, body.radius):
            raise ValueError("creature spawn overlaps a solid entity")
        return self._spawn_founder(x, y, heading, body, genome, predator, origin)

    def _spawn_founder(
        self, x: float, y: float, heading: float, body: Body, genome: Genome | None,
        predator: bool = False, origin: str = "founder",
    ) -> int:
        energy = min(body.capacity, self.config.start_energy)
        creature = self._add_creature(x, y, heading, energy, body, genome, predator=predator, origin=origin)
        self._energy_introduced += energy
        return creature.id

    def _add_creature(
        self, x: float, y: float, heading: float, energy: float, body: Body, genome: Genome | None,
        parent: LineageRecord | None = None, *, predator: bool = False, origin: str = "founder",
    ) -> Creature:
        creature = Creature(self._next_id, x, y, heading % tau, energy, body, genome)
        creature.predator = predator
        creature.origin = "natural birth" if parent is not None and origin == "founder" else origin
        if self.ecosystem:
            creature.region = self.ecosystem.region_at(x, y)
        if self.species and genome:
            creature.species = self.species.join(genome, predator, self.tick + int(parent is not None))
        if genome is not None:
            self._brains[creature.id] = NeuralPolicy(genome)
        depth = 0 if parent is None else parent.depth + 1
        self._lineage[creature.id] = LineageRecord(
            creature.id, None if parent is None else parent.creature_id,
            depth, self.tick + int(creature.origin == "natural birth"),
        )
        self._deepest_ancestry = max(self._deepest_ancestry, depth)
        self._creatures[creature.id] = creature
        self._max_creature_radius = max(self._max_creature_radius, body.radius)
        self._creature_index.add(creature.id, x, y)
        self._next_id += 1
        return creature

    def genome(self, creature_id: int) -> Genome | None:
        return self._creatures[creature_id].genome

    def specimen(self, creature_id: int) -> Creature:
        """Get worker-owned lifetime counters, including after removal if retained."""
        return self._creatures[creature_id]

    def introduce_genome(self, genome: Genome) -> int:
        if len(self._creatures) >= self.config.population_limit:
            raise ValueError("population limit reached")
        genome = self._founder(genome)
        body = self._body(genome)
        position = self._sample_position(body.radius, avoid_creatures=True)
        if position is None:
            raise ValueError("no free position for the transferred organism")
        return self._spawn_founder(*position, self._rng.random() * tau, body, genome, origin="lab transfer")

    def ancestry(self, creature_id: int) -> list[dict]:
        """Return a creature's lineage from itself back to its founder."""
        record = self._lineage[creature_id]
        ancestry = [asdict(record)]
        while record.parent_id is not None:
            record = self._lineage[record.parent_id]
            ancestry.append(asdict(record))
        return ancestry

    def inspect(self, creature_id: int) -> dict:
        creature = self._creatures[creature_id]
        brain = self._brains.get(creature_id)
        return {
            **asdict(creature),
            "genome": creature.genome.to_dict() if creature.genome else None,
            "ancestry": self.ancestry(creature_id),
            "descendants": self.descendants(creature_id),
            "activations": dict(brain.network.values) if brain and creature.last_action else None,
            "species_info": self.species.summary(creature.species) if self.species else None,
            "infected": bool(creature.infection_until),
        }

    def descendants(self, creature_id: int, limit: int = 48) -> dict:
        branch = {creature_id}
        records = []
        for item in self._lineage.values():
            if item.parent_id in branch:
                branch.add(item.creature_id)
                if len(records) < limit:
                    records.append(asdict(item))
        return {"total": len(branch) - 1, "records": records}

    def render_state(self) -> dict:
        mutated = {row["offspring"] for row in self.mutation_history
                   if row["genome_changed"] and self.tick - row["tick"] <= self.config.tick_hz}
        return {
            "width": self.config.width, "height": self.config.height, "tick_hz": self.config.tick_hz,
            "metrics": self.metrics(),
            "creatures": [
                {
                    "id": c.id, "x": c.x, "y": c.y, "heading": c.heading,
                    "radius": c.body.radius, "sensor": c.body.sensor_range,
                    "energy": c.energy / c.body.capacity, "health": c.health,
                    "traits": c.genome.traits.values() if c.genome else (1, 1, 1, 1),
                    "depth": self._lineage[c.id].depth,
                    "born": self._lineage[c.id].born_tick,
                    "region": c.region, "predator": c.predator, "species": c.species,
                    "infected": bool(c.infection_until),
                    **({"mutated": True} if c.id in mutated else {}),
                }
                for c in self._creatures.values()
            ],
            "food": [[item.id, item.x, item.y] for item in self._foods],
            "obstacles": [asdict(item) for item in self._obstacles],
            "ecosystem": self.ecosystem.snapshot() if self.ecosystem else None,
            "species": self.species.snapshot() if self.species else None,
        }

    def spawn_food(self, x: float, y: float) -> int:
        radius = self.config.food_radius
        self._validate_position(x, y, radius)
        if len(self._foods) >= self.config.food_limit:
            raise ValueError("food limit reached")
        if self._intersects_obstacle(x, y, radius):
            raise ValueError("food spawn overlaps an obstacle")
        return self._foods.add(x, y, self.config.food_energy).id

    def _spawn_random_food(self, weighted: bool = False) -> bool:
        for _ in range(48 if weighted else 1):
            position = self._sample_position(self.config.food_radius, avoid_creatures=False)
            if position is None:
                return False
            if weighted and self.ecosystem:
                env = self.ecosystem.conditions[self.ecosystem.region_at(*position)]
                if self.ecosystem.rng.random() * 2.5 >= env.nutrients:
                    continue
            self._foods.add(*position, self.config.food_energy)
            return True
        return False

    def create_obstacle(self, x: float, y: float, radius: float) -> None:
        if not 2 <= radius <= 24 or len(self._obstacles) >= 64:
            raise ValueError("obstacle radius or count exceeds the limit")
        self._validate_position(x, y, radius)
        if self._intersects_creature(x, y, radius) or self._intersects_obstacle(x, y, radius):
            raise ValueError("obstacle overlaps an organism or another obstacle")
        self._obstacles += (Circle(x, y, radius),)
        self._rebuild_obstacles()
        for food in list(self._foods.nearby(x, y, radius + self.config.food_radius)):
            self._foods.remove(food)

    def remove_obstacle(self, x: float, y: float) -> None:
        for index, obstacle in enumerate(self._obstacles):
            if hypot(x - obstacle.x, y - obstacle.y) <= obstacle.radius:
                self._obstacles = self._obstacles[:index] + self._obstacles[index + 1:]
                self._rebuild_obstacles()
                return
        raise ValueError("no obstacle at that position")

    def _rebuild_obstacles(self) -> None:
        self._obstacle_index = SpatialHash(self._obstacle_index.cell_size)
        for index, obstacle in enumerate(self._obstacles):
            self._obstacle_index.add(index, obstacle.x, obstacle.y)
        self._max_obstacle_radius = max((item.radius for item in self._obstacles), default=0)

    def clone_creature(self, creature_id: int) -> int:
        parent = self._creatures[creature_id]
        radius = parent.body.radius
        for index in range(12):
            heading = index * tau / 12
            x = parent.x + cos(heading) * (2 * radius + 0.2)
            y = parent.y + sin(heading) * (2 * radius + 0.2)
            if not (radius <= x <= self.config.width - radius and radius <= y <= self.config.height - radius):
                continue
            if self._intersects_creature(x, y, radius) or self._intersects_obstacle(x, y, radius):
                continue
            if len(self._creatures) >= self.config.population_limit:
                raise ValueError("population limit reached")
            energy = min(parent.body.capacity, self.config.start_energy)
            clone = self._add_creature(x, y, parent.heading, energy, parent.body, parent.genome,
                                       self._lineage[parent.id], predator=parent.predator, origin="clone")
            self._energy_introduced += energy
            return clone.id
        raise ValueError("no open space to clone this organism")

    def set_mutation_rate(self, probability: float) -> None:
        self._mutation_rates = replace(self._mutation_rates, weight=probability, trait=probability)

    def edit_traits(self, creature_id: int, armor: float, tolerance: float) -> None:
        creature = self._creatures[creature_id]
        if creature.genome is None or creature.genome.version != 2:
            raise ValueError("trait editing requires an ecosystem genome")
        genome = replace(creature.genome, traits=replace(creature.genome.traits, armor=armor, tolerance=tolerance))
        if self.species:
            new_species = self.species.join(genome, creature.predator, self.tick)
            self.species.leave(creature.species, self.tick)
            creature.species = new_species
        creature.genome, creature.body, creature.origin = genome, self._body(genome), "edited"

    def _swept_colliders(self, creature: Creature, reach: float) -> Iterator[Circle]:
        yield from self._nearby_obstacles(creature.x, creature.y, reach)
        query_range = reach + self._max_creature_radius
        for entity_id in self._creature_index.nearby(creature.x, creature.y, query_range):
            if entity_id != creature.id:
                other = self._creatures[entity_id]
                yield Circle(other.x, other.y, other.body.radius)

    def _move(self, creature: Creature, action: Action) -> None:
        mobility = self.ecosystem.effects(creature)[0] if self.ecosystem else 1
        x, y, heading, speed = propose_motion(creature, action, self.config, mobility)
        dx, dy = x - creature.x, y - creature.y
        radius = creature.body.radius
        reach = hypot(dx, dy) + radius
        fraction = travel_fraction(
            creature.x, creature.y, dx, dy, radius, self.config,
            self._swept_colliders(creature, reach),
        )
        creature.heading = heading
        creature.speed = speed if fraction == 1 else 0
        if fraction > 0 and (dx != 0 or dy != 0):
            self._creature_index.remove(creature.id, creature.x, creature.y)
            creature.x = min(self.config.width - radius, max(radius, creature.x + dx * fraction))
            creature.y = min(self.config.height - radius, max(radius, creature.y + dy * fraction))
            self._creature_index.add(creature.id, creature.x, creature.y)
            if self.ecosystem:
                region = self.ecosystem.region_at(creature.x, creature.y)
                if region != creature.region:
                    self._ecology_counts["migrations"] += 1
                    creature.region = region

    def _feed(self, creature: Creature) -> None:
        capacity_left = creature.body.capacity - creature.energy
        if capacity_left <= 0:
            return
        reach = creature.body.radius + self.config.food_radius
        item = self._foods.closest_touching(creature.x, creature.y, reach)
        if item is None:
            return
        self._foods.remove(item)
        nourishment = item.energy * (0.32 if creature.predator else 1)
        gained = min(nourishment, capacity_left)
        creature.energy += gained
        creature.acquired += gained
        creature.food_eaten += 1
        self._food_consumed += 1
        self._energy_gained += gained
        self._energy_discarded += item.energy - gained

    def _metabolize(self, creature: Creature, action: Action) -> str | None:
        config = self.config
        _, metabolism, damage = self.ecosystem.effects(creature) if self.ecosystem else (1, 1, 0)
        demand = (creature.body.metabolism * metabolism + creature.body.thrust_cost * action.thrust) * config.dt
        spent = min(demand, creature.energy)
        creature.energy -= spent
        creature.spent += spent
        self._energy_spent += spent
        if spent < demand:
            unmet = (demand - spent) / demand
            creature.health = max(0.0, creature.health - config.starvation_damage * unmet * config.dt)
        creature.age_ticks += 1
        if creature.health <= 0:
            return "starvation"
        if damage:
            creature.health = max(0.0, creature.health - damage * config.dt)
            if creature.health <= 0:
                return "disease" if creature.infection_until and damage <= 0.017 else "environment"
        if creature.age_ticks >= config.max_age_ticks:
            return "old_age"
        return None

    def _try_reproduction(self, parent: Creature) -> None:
        maturity = 2 * self.config.tick_hz
        if (parent.genome is None or parent.age_ticks < max(maturity, parent.next_birth_age)
                or parent.energy < 0.75 * parent.body.capacity
                or len(self._creatures) >= self.config.population_limit):
            return
        genome = mutate_genome(parent.genome, self._genetic_rng, self._innovations, self._mutation_rates)
        body = self._body(genome)
        radius = body.radius
        distance = parent.body.radius + radius + 0.1
        offset = self._genetic_rng.random() * tau
        for index in range(8):
            heading = offset + index * tau / 8
            x, y = parent.x + cos(heading) * distance, parent.y + sin(heading) * distance
            if not (radius <= x <= self.config.width - radius and
                    radius <= y <= self.config.height - radius):
                continue
            if self._intersects_obstacle(x, y, radius) or self._intersects_creature(x, y, radius):
                continue
            energy = min(0.4 * body.capacity, 0.35 * parent.energy)
            self._add_creature(x, y, heading, energy, body, genome, self._lineage[parent.id],
                               predator=parent.predator)
            parent.energy -= energy
            parent.next_birth_age = parent.age_ticks + maturity
            self._births += 1
            parent.offspring += 1
            parent_edges = {(edge.source, edge.target, edge.enabled) for edge in parent.genome.connections}
            offspring_edges = {(edge.source, edge.target, edge.enabled) for edge in genome.connections}
            self.mutation_history.append({"tick": self.tick + 1, "parent": parent.id,
                "offspring": self._next_id - 1, "physical": genome.traits != parent.genome.traits,
                "structural": parent_edges != offspring_edges, "genome_changed": genome != parent.genome})
            break

    def _observe(self, creature: Creature) -> Observation:
        base = observe(creature, self._foods)
        if not self.ecosystem:
            return base
        x, y = creature.x, creature.y
        radius = creature.body.sensor_range
        heading_x, heading_y = cos(creature.heading), sin(creature.heading)
        threat = left = right = prey = 0.0
        for key in self._creature_index.nearby(x, y, radius):
            if key == creature.id:
                continue
            other = self._creatures[key]
            dx, dy = other.x - x, other.y - y
            signal = 1 - hypot(dx, dy) / radius
            if other.predator and not creature.predator:
                threat = max(threat, signal)
                if -heading_y * dx + heading_x * dy >= 0:
                    left = max(left, signal)
                else:
                    right = max(right, signal)
            elif not other.predator and heading_x * dx + heading_y * dy > 0:
                prey = max(prey, signal)
        side = radius * 0.45
        field = self.ecosystem.field
        temperature = self.ecosystem.conditions[creature.region].temperature
        return replace(base, predator_near=threat, prey_forward=prey, predator_left=left, predator_right=right,
                       temperature=min(1, max(0, (temperature + 16) / 64)),
                       chemical=field.sample(x, y) if self.communication else 0,
                       chemical_left=field.sample(x - heading_y * side, y + heading_x * side) if self.communication else 0,
                       chemical_right=field.sample(x + heading_y * side, y - heading_x * side) if self.communication else 0)

    def _remove(self, creature: Creature, cause: str) -> None:
        self._deaths[cause] += 1
        self._energy_at_death += creature.energy
        self._creature_index.remove(creature.id, creature.x, creature.y)
        record = self._lineage[creature.id]
        record.died_tick, record.cause = self.tick + 1, cause
        if self.species:
            self.species.leave(creature.species, self.tick + 1)
        self._brains.pop(creature.id, None)
        del self._creatures[creature.id]

    def _attack(self, predator: Creature) -> None:
        if not predator.predator or self.tick < predator.attack_ready or predator.energy < 1.35:
            return
        predator.attack_ready = self.tick + max(1, round(self.config.tick_hz * 0.65))
        predator.energy -= 1.35
        predator.spent += 1.35
        predator.attack_attempts += 1
        self._energy_spent += 1.35
        self._ecology_counts["attacks"] += 1
        dx, dy = cos(predator.heading), sin(predator.heading)
        best = None
        distance_to_best = float("inf")
        for key in self._creature_index.nearby(
                predator.x, predator.y, predator.body.radius + self._max_creature_radius + 3.5):
            prey = self._creatures[key]
            if prey.predator:
                continue
            x, y = prey.x - predator.x, prey.y - predator.y
            distance = hypot(x, y)
            if distance > predator.body.radius + prey.body.radius + 3.5 or dx * x + dy * y < distance * 0.35:
                continue
            if distance < distance_to_best or (distance == distance_to_best and best and prey.id < best.id):
                best, distance_to_best = prey, distance
        if best is None:
            return
        predator.attack_hits += 1
        best.health = max(0.0, best.health - 0.40 / best.body.armor)
        if best.health == 0:
            transferred = min(best.energy * 0.72, predator.body.capacity - predator.energy)
            predator.energy += transferred
            predator.acquired += transferred
            predator.kills += 1
            best.energy -= transferred
            self._ecology_counts["predations"] += 1
            self._remove(best, "predation")

    def introduce_disease(self, creature_id: int, source: str = "transmission") -> None:
        if not self.ecosystem:
            raise ValueError("disease requires an ecosystem")
        creature = self._creatures[creature_id]
        if creature.infection_until or self.tick < creature.immune_until:
            raise ValueError("the creature is already infected or immune")
        creature.infection_until = self.tick + 8 * self.config.tick_hz
        creature.infectious_at = self.tick + self.config.tick_hz
        self._ecology_counts["infections"] += 1
        if source == "creator":
            self.ecosystem.events.append({"kind": "disease", "region": creature.region,
                                          "tick": self.tick, "source": source})

    def _update_ecology(self) -> None:
        env = self.ecosystem
        for creature in self._creatures.values():
            if 0 < creature.infection_until <= self.tick:
                creature.infection_until = 0
                creature.infectious_at = 0
                creature.immune_until = self.tick + self.config.tick_hz * 12
                creature.health = min(1, creature.health + 0.12)
                self._ecology_counts["recoveries"] += 1
        if self.tick % env.stride:
            return
        elapsed = env.stride / self.config.tick_hz
        infectious = {c.id for c in self._creatures.values() if c.infection_until and c.infectious_at <= self.tick}
        if infectious:
            for creature in self._creatures.values():
                if creature.infection_until or self.tick < creature.immune_until:
                    continue
                nearby = sum(key in infectious for key in self._creature_index.nearby(creature.x, creature.y, 11))
                if nearby and env.rng.random() < 1 - exp(-0.75 * elapsed * nearby):
                    self.introduce_disease(creature.id)
        if any(condition.washout for condition in env.conditions.values()):
            for item in list(self._foods):
                chance = env.conditions[env.region_at(item.x, item.y)].washout
                if chance and env.rng.random() < chance * elapsed:
                    self._foods.remove(item)
                    self._ecology_counts["food_washed"] += 1

    def _regenerate(self) -> None:
        if self.ecosystem:
            biome = self.ecosystem.single_biome
            conditions = (self.ecosystem.conditions[biome],) if biome else self.ecosystem.conditions.values()
            mean = sum(c.nutrients for c in conditions) / len(conditions)
            self._ecological_food_credit += self.config.food_per_second * self.config.dt * mean
            opportunities = int(self._ecological_food_credit)
            self._ecological_food_credit -= opportunities
        else:
            opportunities, self._food_credit = divmod(
                self._food_credit + self.config.food_per_second, self.config.tick_hz
            )
        for _ in range(min(opportunities, self.config.food_limit - len(self._foods))):
            if not self._spawn_random_food(weighted=self.ecosystem is not None):
                break

    def step(self, ticks: int = 1) -> None:
        if type(ticks) is not int or ticks < 0:
            raise ValueError("ticks must be a nonnegative integer")
        for _ in range(ticks):
            if self.ecosystem:
                self._update_ecology()
            actions = {}
            for creature in self._creatures.values():
                observation = self._observe(creature)
                action = self._brains.get(creature.id, self._policy)(creature.id, observation)
                creature.last_observation = observation
                creature.last_action = action
                actions[creature.id] = action
            order = list(actions)
            self._priority_rng.shuffle(order)
            for creature_id in order:
                self._move(self._creatures[creature_id], actions[creature_id])
            self._priority_rng.shuffle(order)
            if self.ecosystem:
                for creature_id in order:
                    creature = self._creatures.get(creature_id)
                    if creature is None:
                        continue
                    action = actions[creature_id]
                    if action.attack:
                        self._attack(creature)
                    cost = action.signal * 0.95 * self.config.dt
                    if self.communication and cost and creature.energy >= cost:
                        creature.energy -= cost
                        creature.spent += cost
                        creature.emissions += 1
                        self._energy_spent += cost
                        self.ecosystem.field.emit(creature.x, creature.y, action.signal * self.config.dt * 0.8)
                        self._ecology_counts["signals"] += 1
            for creature_id in order:
                action = actions[creature_id]
                creature = self._creatures.get(creature_id)
                if creature is None:
                    continue
                if action.feed:
                    self._feed(creature)
                cause = self._metabolize(creature, action)
                if cause is not None:
                    self._remove(creature, cause)
            if self.config.reproduction:
                for creature_id in order:
                    if actions[creature_id].reproduce and creature_id in self._creatures:
                        self._try_reproduction(self._creatures[creature_id])
            self._regenerate()
            self.tick += 1
            if self.ecosystem:
                self.ecosystem.update(self.tick)
            if self.species and self.tick % self.config.tick_hz == 0:
                self.species.sample(self.tick, Counter(c.species for c in self._creatures.values() if c.species))
                self.population_history.append({"tick": self.tick, "population": len(self._creatures),
                                                "births": self._births, "deaths": sum(self._deaths.values())})

    def analytics(self) -> dict:
        genomes = [c.genome for c in self._creatures.values() if c.genome]
        count = min(12, len(genomes))
        sample = [genomes[i * len(genomes) // count] for i in range(count)]
        distances = [genetic_distance(genome, other) for i, genome in enumerate(sample) for other in sample[i + 1:]]
        traits = {name: [getattr(genome.traits, name) for genome in genomes]
                  for name in ("size", "speed", "sensing", "efficiency", "armor", "tolerance")}
        return {"genetic_distance": fsum(distances) / len(distances) if distances else None,
                "genetic_sample": count, "traits": traits, "mutations": list(self.mutation_history)}

    def metrics(self) -> dict[str, object]:
        population = len(self._creatures)
        energy = fsum(creature.energy for creature in self._creatures.values())
        return {
            "tick": self.tick,
            "simulation_seconds": self.tick / self.config.tick_hz,
            "population": population,
            "food": len(self._foods),
            "food_consumed": self._food_consumed,
            "births": self._births,
            "deepest_ancestry": self._deepest_ancestry,
            "deaths": dict(self._deaths),
            "mean_energy": energy / population if population else None,
            **({"ecology": {**self._ecology_counts, "predators": sum(c.predator for c in self._creatures.values()),
                            "infected": sum(bool(c.infection_until) for c in self._creatures.values())}}
               if self.ecosystem else {}),
            "energy": {
                "introduced": self._energy_introduced,
                "gained": self._energy_gained,
                "spent": self._energy_spent,
                "discarded_from_food": self._energy_discarded,
                "removed_on_death": self._energy_at_death,
                "living": energy,
            },
        }

    def snapshot(self) -> dict[str, object]:
        return {
            "config": asdict(self.config),
            "metrics": self.metrics(),
            "creatures": [asdict(creature) for creature in self._creatures.values()],
            "food": [asdict(item) for item in self._foods],
            "obstacles": [asdict(item) for item in self._obstacles],
            "lineage": [asdict(record) for record in self._lineage.values()],
            **({"ecosystem": self.ecosystem.snapshot(), "species": self.species.snapshot()} if self.ecosystem else {}),
        }
