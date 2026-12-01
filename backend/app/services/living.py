import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import logging
from os import environ
from pathlib import Path
from time import monotonic, time_ns

from sqlalchemy.exc import SQLAlchemyError

from ..config import WorldConfig
from ..evolution.genome import Genome
from ..schemas.living import EditTraits, Event, Mutation, Placement, Playback, SpecimenCommand, Speed, Tune, WorldCommand, WorldRequest
from ..simulation.physics import Circle
from ..simulation.world import World
from ..training.checkpoints import load_genome
from .library import DamagedWorld, Library


ROOT = Path(__file__).resolve().parents[3]
PRESETS = json.loads((ROOT / "presets/catalog.json").read_text(encoding="utf-8"))
OPTIONS = {preset["id"]: preset for preset in PRESETS}
CHAMPION = ROOT / "experiments/results/milestone-2-seed-42/champion.json"
SNAPSHOT_HZ = int(environ.get("EVOLUTIONX_SNAPSHOT_HZ", "12"))
if not 8 <= SNAPSHOT_HZ <= 24:
    raise ValueError("EVOLUTIONX_SNAPSHOT_HZ must be between 8 and 24")
LOGGER = logging.getLogger(__name__)


class StaleWorld(ValueError):
    pass


class LivingWorld:
    """Own the mutable simulation on one worker thread and publish immutable frames."""

    def __init__(self, library: Library, *, storage_error: str | None = None) -> None:
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="living-world")
        self.library = library
        self.storage_error = storage_error
        self.frame = {}
        self.epoch = time_ns() // 1_000
        self.revision = 0
        self.credit = 0.0
        self.saved_id = None
        self.saved_at = None
        self.autosave = 30
        self.last_save_attempt = monotonic()
        self.dirty = False
        self.tracked = False
        self.save_error = None
        self.recovered = False
        self.interventions = []

    def boot(self) -> dict:
        prefs = self.library.settings()
        self.autosave = 0 if self.storage_error else prefs["autosave"]
        if prefs["active_id"]:
            try:
                return self.resume(prefs["active_id"], startup=True)
            except DamagedWorld as exc:
                self.initialize(WorldRequest(playing=False), track=False)
                self.save_error = str(exc)
                return self.publish()
        return self.initialize(WorldRequest(playing=False), track=False)

    async def submit(self, function, *args):
        return await asyncio.get_running_loop().run_in_executor(self.worker, function, *args)

    def initialize(self, request: WorldRequest, *, speed: float = 1, track: bool = True, replace_saved: bool = True) -> dict:
        preset = OPTIONS[request.preset]
        obstacles = () if request.preset == "custom" else (
            Circle(83, 68, 12), Circle(287, 158, 17), Circle(313, 55, 9)
        )
        if request.preset == "extreme":
            obstacles += (Circle(165, 95, 14), Circle(230, 147, 16), Circle(130, 175, 12))
        champion = load_genome(CHAMPION) if request.stock == "champion" else None
        population = request.population if request.population is not None else preset["population"]
        config = WorldConfig(
            seed=request.seed, width=384, height=225, body_radius=2.65, food_radius=1.25,
            initial_creatures=population,
            initial_food=request.food if request.food is not None else preset["food"],
            food_per_second=request.regeneration if request.regeneration is not None else preset["regeneration"],
            metabolism=request.metabolism if request.metabolism is not None else preset["metabolism"],
            food_limit=480, population_limit=max(100, population), energy_capacity=52, start_energy=33,
            max_speed=18, acceleration=29, sensor_range=34, thrust_cost=0.55,
            drag=request.drag, reproduction=request.reproduction,
        )
        fraction = request.predators if request.predators is not None else preset.get("predators", 0.10)
        world = World(config, obstacles=obstacles, neural=True, founder_genome=champion,
                      ecosystem=True, predator_fraction=fraction, biome=request.biome,
                      communication=request.communication)
        if replace_saved:
            self.saved_id = self.saved_at = None
            self.interventions = []
            self.recovered = False
        self.tracked, self.dirty, self.save_error = track, track, None
        self.last_save_attempt = monotonic()
        self.world = world
        self.request = request
        self.playing = request.playing
        self.speed = speed
        self.epoch += 1
        self.credit = 0
        return self.publish()

    def publish(self) -> dict:
        self.revision += 1
        self.frame = {
            **self.world.render_state(), "epoch": self.epoch, "revision": self.revision,
            "snapshot_hz": SNAPSHOT_HZ,
            "playing": self.playing, "speed": self.speed, "seed": self.request.seed,
            "preset": self.request.preset, "name": self.request.name or OPTIONS[self.request.preset]["name"],
            "stock": self.request.stock,
            "persistence": {"id": self.saved_id, "saved_at": self.saved_at, "dirty": self.dirty,
                            "error": self.save_error or self.storage_error, "recovered": self.recovered,
                            "autosave": self.autosave},
            "extinction": self.request.extinction, "interventions": list(self.interventions),
            "population_history": list(self.world.population_history)[-60:],
        }
        return self.frame

    def save(self, epoch: int, name: str | None = None) -> dict:
        self.check_epoch(epoch)
        self.last_save_attempt = monotonic()
        try:
            row = self.library.save(self.saved_id, name or self.request.name or OPTIONS[self.request.preset]["name"],
                                    self.world, self.request, self.playing, self.speed, self.interventions)
        except (SQLAlchemyError, ValueError, OSError) as exc:
            self.save_error = "The world could not be saved. Previous committed snapshots are still available."
            self.publish()
            raise ValueError(self.save_error) from exc
        self.saved_id, self.saved_at = row["id"], row["modified"]
        self.request = self.request.model_copy(update={"name": row["name"]})
        self.dirty, self.tracked, self.recovered, self.save_error = False, True, False, None
        return self.publish()

    def resume(self, key: str, *, startup: bool = False, before_tick: int | None = None) -> dict:
        row, saved_at, recovered, (world, request, speed, interventions) = self.library.load(key, before_tick=before_tick)
        self.library.set_active(key)
        self.world = world
        self.request = request.model_copy(update={"name": row["name"]})
        self.speed, self.playing = speed, request.playing and not (startup or recovered)
        self.saved_id, self.saved_at = key, saved_at
        self.interventions = interventions
        self.tracked, self.dirty, self.recovered, self.save_error = True, False, recovered, None
        self.last_save_attempt = monotonic()
        self.epoch += 1
        self.credit = 0
        return self.publish()

    def rename(self, key: str, name: str) -> dict:
        row = self.library.rename(key, name)
        if self.saved_id == key:
            self.request = self.request.model_copy(update={"name": name})
            self.publish()
        return row

    def delete(self, key: str) -> dict:
        self.library.delete(key)
        if self.saved_id == key:
            self.saved_id = self.saved_at = None
            self.tracked = self.dirty = False
            self.publish()
        return {"deleted": key}

    def set_autosave(self, seconds: int) -> dict:
        prefs = self.library.settings(seconds)
        self.autosave = seconds
        self.last_save_attempt = monotonic()
        self.publish()
        return prefs

    def command(self, command: WorldCommand) -> dict:
        self.check_epoch(command.epoch)
        if command.type == "reset":
            return self.initialize(self.request.model_copy(update={"playing": self.playing}), speed=self.speed,
                                   replace_saved=False)
        if isinstance(command, Speed):
            self.speed = command.value
        elif isinstance(command, Playback):
            self.playing = command.type == "play"
            self.credit = 0
        elif isinstance(command, Placement):
            if command.type in ("spawn", "spawn_predator"):
                self.world.spawn_creature(command.x, command.y, predator=command.type == "spawn_predator",
                                          origin="creator")
            elif command.type == "food":
                self.world.spawn_food(command.x, command.y)
            elif command.type == "obstacle":
                self.world.create_obstacle(command.x, command.y, command.radius)
            else:
                self.world.remove_obstacle(command.x, command.y)
        elif isinstance(command, Event):
            self.world.ecosystem.trigger(command.kind, command.region, command.seconds, command.intensity, "creator")
        elif isinstance(command, Tune):
            self.world.ecosystem.tune(command.region, command.temperature, command.nutrients)
        elif isinstance(command, SpecimenCommand):
            if command.type == "infect":
                self.world.introduce_disease(command.creature_id, source="creator")
            else:
                self.world.clone_creature(command.creature_id)
        elif isinstance(command, EditTraits):
            self.world.edit_traits(command.creature_id, command.armor, command.tolerance)
        elif isinstance(command, Mutation):
            self.world.set_mutation_rate(command.value)
        self.tracked = self.dirty = True
        return self.publish()

    def check_epoch(self, epoch: int) -> None:
        if epoch != self.epoch:
            raise StaleWorld("The active ecosystem has changed. Refresh its state and try again.")

    def inspect(self, creature_id: int, epoch: int) -> dict:
        self.check_epoch(epoch)
        return {"epoch": epoch, "tick": self.world.tick, **self.world.inspect(creature_id)}

    def analytics(self, epoch: int) -> dict:
        self.check_epoch(epoch)
        return self.world.analytics()

    def transfer(self, genome: Genome) -> dict:
        creature_id = self.world.introduce_genome(genome)
        self.tracked = self.dirty = True
        return {"id": creature_id, "frame": self.publish()}

    def export_creature(self, creature_id: int, epoch: int) -> Genome:
        self.check_epoch(epoch)
        genome = self.world.genome(creature_id)
        if genome is None:
            raise ValueError("This organism does not have a portable neural genome")
        return genome

    def advance(self, elapsed: float) -> None:
        if not self.playing:
            return
        self.credit = min(24, self.credit + min(elapsed, 0.2) * self.world.config.tick_hz * self.speed)
        ticks = min(14, int(self.credit))
        if ticks:
            self.credit -= ticks
            self.world.step(ticks)
            self.dirty = True
            self.handle_extinction()
            self.publish()

    def handle_extinction(self) -> None:
        mode = self.request.extinction
        if mode == "natural":
            return
        population, tick = len(self.world._creatures), self.world.tick
        if mode == "resilience" and population <= 2:
            if self.interventions and tick - self.interventions[-1]["tick"] < 5 * self.world.config.tick_hz:
                return
            count = 0
            for _ in range(min(6 - population, self.world.config.population_limit - population)):
                pos = self.world._sample_position(self.world.config.body_radius * 1.25, avoid_creatures=True)
                if pos is not None:
                    self.world.spawn_creature(*pos, origin="resilience")
                    count += 1
            self.interventions.append({"mode": mode, "tick": tick, "detail": f"Introduced {count} founders"})
        elif not population and mode != "resilience":
            already = any(row["mode"] == mode for row in self.interventions)
            if not already and mode == "experiment":
                self.initialize(self.request.model_copy(update={"playing": True}), speed=self.speed, replace_saved=False)
                detail = "Restarted using the original configuration and seed"
            elif not already and self.saved_id:
                try:
                    self.resume(self.saved_id, before_tick=tick)
                    detail = f"Restored checkpoint at tick {self.world.tick}"
                except DamagedWorld:
                    self.playing = False
                    detail = "Paused because no earlier populated checkpoint is available"
            else:
                self.playing = False
                detail = "Paused at extinction"
            self.interventions.append({"mode": mode, "tick": tick, "detail": detail})
            self.dirty = True
        self.interventions = self.interventions[-100:]

    def autosave_if_due(self) -> None:
        if self.tracked and self.autosave and self.dirty and monotonic() - self.last_save_attempt >= self.autosave:
            try:
                self.save(self.epoch)
            except ValueError:
                LOGGER.exception("Automatic world save failed")

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        last = loop.time()
        while True:
            await asyncio.sleep(max(0, last + 1 / SNAPSHOT_HZ - loop.time()))
            now = loop.time()
            if self.frame["playing"]:
                await self.submit(self.advance, now - last)
            if self.tracked and self.autosave and self.dirty and now - self.last_save_attempt >= self.autosave:
                await self.submit(self.autosave_if_due)
            last = now

    async def close(self) -> None:
        def finish():
            try:
                if self.tracked and self.dirty and self.autosave:
                    self.save(self.epoch)
            except ValueError:
                LOGGER.exception("Final world save failed")
            finally:
                self.library.close()

        try:
            await self.submit(finish)
        finally:
            await asyncio.to_thread(self.worker.shutdown, cancel_futures=True)
